# -*- coding: utf-8 -*-
# © 2026 TecnoBear — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
"""El esquema de Supabase corrido de verdad en un Postgres local (si está instalado): las
descargas por día del plan gratis y las colecciones del plan Premium (PLN-001, PLN-002).
auth.users y auth.uid() son de mentira, como los pone Supabase."""
import glob
import os
import shutil
import socket
import subprocess
import tempfile
import time

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BIN = sorted(glob.glob("/usr/lib/postgresql/*/bin"))
BIN = BIN[-1] if BIN else os.path.dirname(shutil.which("initdb") or "")

STUB = """
create role anon nologin; create role authenticated nologin;
create schema auth;
create table auth.users (id uuid primary key, email text);
create function auth.uid() returns uuid language sql stable as
  $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
grant usage on schema auth to authenticated, anon;
grant usage on schema public to authenticated, anon;
-- storage de mentira, como el de Supabase (buckets, objects con RLS y foldername)
create schema storage;
create table storage.buckets (id text primary key, name text, public boolean, file_size_limit bigint, allowed_mime_types text[]);
create table storage.objects (id bigserial primary key, bucket_id text references storage.buckets (id), name text, owner uuid default auth.uid());
alter table storage.objects enable row level security;
create function storage.foldername(name text) returns text[] language sql immutable as
  $$ select (string_to_array(name, '/'))[1:array_length(string_to_array(name, '/'), 1) - 1] $$;
grant usage on schema storage to authenticated, anon;
grant select, insert, delete on storage.objects to authenticated;
grant select on storage.objects to anon;
grant usage on all sequences in schema storage to authenticated;
"""
GRANTS = """
grant select, insert, update, delete on all tables in schema public to authenticated;
grant select on all tables in schema public to anon;
"""
U = {"gratis": "00000000-0000-0000-0000-00000000000a", "pro": "00000000-0000-0000-0000-00000000000b",
     "admin": "00000000-0000-0000-0000-00000000000c", "otro": "00000000-0000-0000-0000-00000000000d"}


@pytest.fixture(scope="module")
def pg():
    if not os.path.exists(os.path.join(BIN, "initdb")):
        pytest.skip("sin Postgres local")
    d = tempfile.mkdtemp(prefix="tb_pg_")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    run = lambda *a, **k: subprocess.run(a, check=True, capture_output=True, text=True, **k)
    usuario = {}
    if os.geteuid() == 0:                      # initdb no corre como root
        usuario = {"user": "postgres"} if _hay_usuario("postgres") else None
        if usuario is None:
            pytest.skip("sin usuario postgres")
        shutil.chown(d, "postgres")
    def como(*a):
        if usuario:
            return run("runuser", "-u", "postgres", "--", *a)
        return run(*a)
    como(os.path.join(BIN, "initdb"), "-D", d + "/data", "-A", "trust", "-U", "postgres")
    como(os.path.join(BIN, "pg_ctl"), "-D", d + "/data", "-l", d + "/log", "-o", "-p %d -k %s -h 127.0.0.1" % (port, d), "-w", "start")
    psql = lambda sql, rol=None, uid=None: _psql(port, sql, rol, uid)
    psql(STUB)
    for k, v in U.items():
        psql("insert into auth.users values ('%s', '%s@x.com')" % (v, k))
    esquema = open(os.path.join(REPO, "supabase", "esquema.sql"), encoding="utf-8").read()
    psql(esquema)
    psql(esquema)                              # se puede correr más de una vez
    psql(GRANTS)
    psql("update perfiles set rol = 'pro' where id = '%s'; update perfiles set rol = 'admin' where id = '%s'"
         % (U["pro"], U["admin"]))
    yield psql
    como(os.path.join(BIN, "pg_ctl"), "-D", d + "/data", "-m", "immediate", "stop")
    shutil.rmtree(d, ignore_errors=True)


def _hay_usuario(n):
    import pwd
    try:
        pwd.getpwnam(n)
        return True
    except KeyError:
        return False


def _psql(port, sql, rol=None, uid=None):
    pre = ""
    if rol:
        pre = "set role %s; " % rol
    if uid:
        pre += "select set_config('request.jwt.claim.sub', '%s', false); " % uid
    r = subprocess.run(["psql", "-h", "127.0.0.1", "-p", str(port), "-U", "postgres", "-d", "postgres", "-X", "-q",
                        "-t", "-A", "-v", "ON_ERROR_STOP=1", "-c", pre + sql] if pre else
                       ["psql", "-h", "127.0.0.1", "-p", str(port), "-U", "postgres", "-d", "postgres", "-X", "-q",
                        "-t", "-A", "-v", "ON_ERROR_STOP=1"], input=None if pre else sql,
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    return r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""


def como(pg, quien, sql):
    return pg(sql, "authenticated", U[quien])


@pytest.mark.spec("PLN-001")
def test_cinco_descargas_por_dia_y_herramienta(pg):
    import json
    for i in range(1, 6):
        r = json.loads(como(pg, "gratis", "select registrar_descarga('llaveros')"))
        assert r == {"usadas": i, "limite": 5}
    with pytest.raises(RuntimeError, match="limite_descargas"):
        como(pg, "gratis", "select registrar_descarga('llaveros')")
    assert json.loads(como(pg, "gratis", "select cupo_descarga('llaveros')")) == {"usadas": 5, "limite": 5}
    # otra herramienta tiene su propio cupo
    assert json.loads(como(pg, "gratis", "select registrar_descarga('mate')"))["usadas"] == 1
    # ayer no cuenta: se renueva cada día (el de Argentina)
    pg("update descargas set dia = dia - 1 where autor = '%s'" % U["gratis"])
    assert json.loads(como(pg, "gratis", "select cupo_descarga('llaveros')")) == {"usadas": 0, "limite": 5}
    # Premium y admin: sin límite
    for quien in ("pro", "admin"):
        for _ in range(7):
            r = json.loads(como(pg, quien, "select registrar_descarga('chapita')"))
        assert r["limite"] is None and r["usadas"] == 7
    with pytest.raises(RuntimeError, match="herramienta_invalida"):
        como(pg, "gratis", "select registrar_descarga('../nada')")
    with pytest.raises(RuntimeError, match="sin_cuenta"):
        pg("select registrar_descarga('mate')", "authenticated", None)
    with pytest.raises(RuntimeError, match="permission denied"):
        pg("select registrar_descarga('mate')", "anon", None)


@pytest.mark.spec("PLN-001")
def test_el_registro_no_se_toca_desde_la_web(pg):
    with pytest.raises(RuntimeError, match="row-level security|permission"):
        como(pg, "gratis", "insert into descargas (autor, herramienta, dia) values ('%s', 'mate', current_date)" % U["gratis"])
    como(pg, "gratis", "delete from descargas")              # sin política: no borra nada
    assert int(pg("select count(*) from descargas where autor = '%s'" % U["gratis"])) > 0
    assert int(como(pg, "gratis", "select count(*) from descargas where autor <> auth.uid()")) == 0


@pytest.mark.spec("PLN-002")
def test_colecciones_cinco_disenos_premium(pg):
    ins = "insert into disenos (herramienta, nombre, datos) values ('llaveros', 'D%d', '{\"c\": {\"nombres\": \"Lucas\"}}')"
    with pytest.raises(RuntimeError, match="row-level security"):
        como(pg, "gratis", ins % 0)
    for i in range(5):
        como(pg, "pro", ins % i)
    with pytest.raises(RuntimeError, match="limite_disenos"):
        como(pg, "pro", ins % 5)
    como(pg, "pro", "insert into disenos (herramienta, nombre, datos) values ('mate', 'otro', '{}')")   # otra herramienta
    assert como(pg, "pro", "select count(*) from disenos where herramienta = 'llaveros'") == "5"
    assert como(pg, "otro", "select count(*) from disenos") == "0"                   # no ve los ajenos
    # renombrar no cambia dueño ni herramienta
    como(pg, "pro", "update disenos set nombre = 'Nuevo', herramienta = 'mate', autor = '%s' where nombre = 'D0'" % U["otro"])
    assert como(pg, "pro", "select herramienta || ':' || autor from disenos where nombre = 'Nuevo'") == "llaveros:" + U["pro"]
    # borrar libera lugar
    como(pg, "pro", "delete from disenos where nombre = 'Nuevo'")
    como(pg, "pro", ins % 9)
    # si deja Premium: los ve y los borra, pero no guarda más
    pg("update perfiles set rol = 'usuario' where id = '%s'" % U["pro"])
    assert como(pg, "pro", "select count(*) from disenos where herramienta = 'llaveros'") == "5"
    como(pg, "pro", "delete from disenos where nombre = 'D1'")
    with pytest.raises(RuntimeError, match="row-level security"):
        como(pg, "pro", ins % 7)
    pg("update perfiles set rol = 'pro' where id = '%s'" % U["pro"])
    with pytest.raises(RuntimeError, match="check"):
        como(pg, "pro", "insert into disenos (herramienta, nombre, datos) values ('llaveros', '', '{}')")


def _foto(uid, n="abcdefgh"):
    return "%s/%s.jpg" % (uid, n)


def _make(pg, quien, herramienta="medallas", n="abcdefgh"):
    return como(pg, quien, "insert into makes (nombre, herramienta, foto, miniatura, texto) values "
                "('Ana', '%s', '%s', '%s', 'Me salió así') returning id" % (herramienta, _foto(U[quien], n), _foto(U[quien], n + "_t")))


@pytest.mark.spec("MAK-001")
def test_makes_suben_las_cuentas_y_las_ve_cualquiera(pg):
    mid = _make(pg, "otro")
    assert mid
    # sin cuenta también se ven
    assert pg("select count(*) from makes where id = %s" % mid, "anon", None) == "1"
    # no se puede subir a nombre de otro ni con la foto en la carpeta de otro
    with pytest.raises(RuntimeError, match="row-level security"):
        como(pg, "gratis", "insert into makes (nombre, herramienta, foto, miniatura) values ('X', 'mate', '%s', '%s')"
             % (_foto(U["otro"]), _foto(U["otro"], "abcdefgh_t")))
    with pytest.raises(RuntimeError, match="check|row-level security"):
        como(pg, "gratis", "insert into makes (nombre, herramienta, foto, miniatura) values ('X', 'mate', '../x.jpg', '../y.jpg')")
    with pytest.raises(RuntimeError, match="check"):
        _make(pg, "gratis", herramienta="nada")
    # no se puede marcar como oculta ni con denuncias al subir (la base lo pone en cero)
    como(pg, "gratis", "insert into makes (nombre, herramienta, foto, miniatura, denuncias) values ('X', 'mate', '%s', '%s', 0)"
         % (_foto(U["gratis"], "zzzzzzzz"), _foto(U["gratis"], "zzzzzzzz_t")))
    # sólo el admin cambia una ajena; el autor o el admin la borran
    como(pg, "gratis", "update makes set texto = 'hack' where id = %s" % mid)
    assert pg("select texto from makes where id = %s" % mid) == "Me salió así"
    como(pg, "gratis", "delete from makes where id = %s" % mid)
    assert pg("select count(*) from makes where id = %s" % mid) == "1"
    como(pg, "admin", "delete from makes where id = %s" % mid)
    assert pg("select count(*) from makes where id = %s" % mid) == "0"


@pytest.mark.spec("MAK-001")
def test_makes_cinco_por_dia(pg):
    pg("delete from makes_envios")
    for i in range(5):
        _make(pg, "pro", n="pro%05d" % i)
    with pytest.raises(RuntimeError, match="limite_makes"):
        _make(pg, "pro", n="pro99999")
    como(pg, "pro", "delete from makes where autor = auth.uid()")            # borrar no saltea el límite
    with pytest.raises(RuntimeError, match="limite_makes"):
        _make(pg, "pro", n="pro88888")
    for i in range(6):
        _make(pg, "admin", n="adm%05d" % i)                                 # el admin no tiene límite


@pytest.mark.spec("MAK-002")
def test_makes_tres_denuncias_la_ocultan(pg):
    mid = _make(pg, "otro", n="denuncia1")
    for quien in ("gratis", "pro"):
        como(pg, quien, "insert into makes_denuncias (make_id) values (%s)" % mid)
    with pytest.raises(RuntimeError, match="duplicate|unique"):
        como(pg, "gratis", "insert into makes_denuncias (make_id) values (%s)" % mid)
    assert pg("select oculto from makes where id = %s" % mid, "anon", None) == "f"
    como(pg, "admin", "insert into makes_denuncias (make_id) values (%s)" % mid)
    assert pg("select count(*) from makes where id = %s" % mid, "anon", None) == "0"          # oculta
    assert como(pg, "otro", "select oculto from makes where id = %s" % mid) == "t"           # el autor la ve
    como(pg, "admin", "update makes set oculto = false where id = %s" % mid)                 # el admin la vuelve a mostrar
    assert pg("select count(*) from makes where id = %s" % mid, "anon", None) == "1"


@pytest.mark.spec("MAK-001")
def test_bucket_cada_uno_en_su_carpeta(pg):
    assert pg("select public::text || ':' || file_size_limit from storage.buckets where id = 'makes'") == "true:2097152"
    como(pg, "gratis", "insert into storage.objects (bucket_id, name) values ('makes', '%s')" % _foto(U["gratis"], "archivo1"))
    with pytest.raises(RuntimeError, match="row-level security"):
        como(pg, "gratis", "insert into storage.objects (bucket_id, name) values ('makes', '%s')" % _foto(U["otro"], "archivo2"))
    como(pg, "gratis", "insert into storage.objects (bucket_id, name) values ('makes', '%s')" % _foto(U["gratis"], "archivo3"))
    como(pg, "gratis", "delete from storage.objects where name = '%s'" % _foto(U["gratis"], "archivo3"))   # el dueño borra
    assert pg("select count(*) from storage.objects where name = '%s'" % _foto(U["gratis"], "archivo3")) == "0"
    como(pg, "otro", "delete from storage.objects where name = '%s'" % _foto(U["gratis"], "archivo1"))
    assert pg("select count(*) from storage.objects where name = '%s'" % _foto(U["gratis"], "archivo1")) == "1"
    como(pg, "admin", "delete from storage.objects where name = '%s'" % _foto(U["gratis"], "archivo1"))
    assert pg("select count(*) from storage.objects where name = '%s'" % _foto(U["gratis"], "archivo1")) == "0"
