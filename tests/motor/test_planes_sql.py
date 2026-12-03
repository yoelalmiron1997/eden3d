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
"""
GRANTS = """
grant select, insert, update, delete on all tables in schema public to authenticated;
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
