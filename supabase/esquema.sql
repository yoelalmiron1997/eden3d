-- © 2026 Eden3D — Yoel Almirón. Todos los derechos reservados. Ver LICENSE.
-- Cuentas y roles de las herramientas de TecnoBear (Supabase).
-- Pegar entero en Supabase → SQL Editor → Run. Se puede correr más de una vez.

-- perfil de cada cuenta con su rol: usuario (gratis) · pro (paquete extra) · admin
create table if not exists public.perfiles (
  id uuid primary key references auth.users (id) on delete cascade,
  email text not null,
  rol text not null default 'usuario' check (rol in ('usuario', 'pro', 'admin')),
  creado timestamptz not null default now()
);

alter table public.perfiles enable row level security;

-- ¿la cuenta que hace la consulta es admin? (security definer: no se mete en bucle con RLS)
create or replace function public.es_admin()
returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.perfiles where id = auth.uid() and rol = 'admin');
$$;

-- cada uno ve su perfil; el admin ve todos
drop policy if exists "ver perfiles" on public.perfiles;
create policy "ver perfiles" on public.perfiles
  for select using (auth.uid() = id or public.es_admin());

-- sólo el admin cambia roles (nadie se puede hacer Pro solo)
drop policy if exists "admin cambia roles" on public.perfiles;
create policy "admin cambia roles" on public.perfiles
  for update using (public.es_admin()) with check (public.es_admin());

-- un admin no se puede sacar el rol a sí mismo (para no quedar sin administradores)
create or replace function public.proteger_admin()
returns trigger language plpgsql as $$
begin
  if old.id = auth.uid() and old.rol = 'admin' and new.rol <> 'admin' then
    raise exception 'No podés quitarte el rol de administrador';
  end if;
  return new;
end $$;
drop trigger if exists proteger_admin on public.perfiles;
create trigger proteger_admin before update on public.perfiles
  for each row execute function public.proteger_admin();

-- cada cuenta nueva arranca como 'usuario'
create or replace function public.nuevo_perfil()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into public.perfiles (id, email) values (new.id, new.email)
  on conflict (id) do nothing;
  return new;
end $$;
drop trigger if exists al_crear_cuenta on auth.users;
create trigger al_crear_cuenta after insert on auth.users
  for each row execute function public.nuevo_perfil();

-- cuentas que ya existían antes de correr este script
insert into public.perfiles (id, email)
  select id, email from auth.users on conflict (id) do nothing;

-- PRIMER ADMIN: después de crear tu cuenta en la web, cambiá el email y corré sólo esto:
-- update public.perfiles set rol = 'admin' where email = 'TU_EMAIL@ejemplo.com';

-- ===========================================================================
-- FEEDBACK DE LA COMUNIDAD (botón "Feedback" de la web)
-- Todos los que tienen cuenta leen el feedback de los demás, dejan el suyo, se suman
-- ("Me sumo") y responden. Cada uno borra lo suyo; el admin marca resuelto y borra todo.
-- ===========================================================================
create table if not exists public.feedback (
  id bigint generated always as identity primary key,
  autor uuid not null default auth.uid() references auth.users (id) on delete cascade,
  nombre text not null check (char_length(nombre) between 1 and 60),
  detalle text not null default '' check (char_length(detalle) <= 90),
  avatar text not null default '' check (char_length(avatar) <= 40000),
  herramienta text not null default 'general'
    check (herramienta in ('general', 'macetas', 'mate', 'sopa', 'topper', 'chapita', 'trofeo', 'logo')),
  tipo text not null default 'idea' check (tipo in ('idea', 'error', 'comentario')),
  texto text not null check (char_length(texto) between 3 and 1000),
  estado text not null default 'abierto' check (estado in ('abierto', 'resuelto')),
  creado timestamptz not null default now()
);
create index if not exists feedback_creado on public.feedback (creado desc);
-- si la tabla ya existía, la lista de herramientas se actualiza (cada herramienta nueva se suma acá)
alter table public.feedback drop constraint if exists feedback_herramienta_check;
alter table public.feedback add constraint feedback_herramienta_check
  check (herramienta in ('general', 'macetas', 'mate', 'sopa', 'topper', 'chapita', 'trofeo', 'logo'));
alter table public.feedback enable row level security;

drop policy if exists "feedback: lo leen las cuentas" on public.feedback;
create policy "feedback: lo leen las cuentas" on public.feedback
  for select to authenticated using (true);
drop policy if exists "feedback: cada uno escribe el suyo" on public.feedback;
create policy "feedback: cada uno escribe el suyo" on public.feedback
  for insert to authenticated with check (autor = auth.uid() and estado = 'abierto');
drop policy if exists "feedback: el admin lo marca resuelto" on public.feedback;
create policy "feedback: el admin lo marca resuelto" on public.feedback
  for update to authenticated using (public.es_admin()) with check (public.es_admin());
drop policy if exists "feedback: borra el autor o el admin" on public.feedback;
create policy "feedback: borra el autor o el admin" on public.feedback
  for delete to authenticated using (autor = auth.uid() or public.es_admin());

create table if not exists public.feedback_respuestas (
  id bigint generated always as identity primary key,
  feedback_id bigint not null references public.feedback (id) on delete cascade,
  autor uuid not null default auth.uid() references auth.users (id) on delete cascade,
  nombre text not null check (char_length(nombre) between 1 and 60),
  avatar text not null default '' check (char_length(avatar) <= 40000),
  texto text not null check (char_length(texto) between 1 and 600),
  creado timestamptz not null default now()
);
create index if not exists feedback_respuestas_fb on public.feedback_respuestas (feedback_id);
alter table public.feedback_respuestas enable row level security;

drop policy if exists "respuestas: las leen las cuentas" on public.feedback_respuestas;
create policy "respuestas: las leen las cuentas" on public.feedback_respuestas
  for select to authenticated using (true);
drop policy if exists "respuestas: cada uno escribe la suya" on public.feedback_respuestas;
create policy "respuestas: cada uno escribe la suya" on public.feedback_respuestas
  for insert to authenticated with check (autor = auth.uid());
drop policy if exists "respuestas: borra el autor o el admin" on public.feedback_respuestas;
create policy "respuestas: borra el autor o el admin" on public.feedback_respuestas
  for delete to authenticated using (autor = auth.uid() or public.es_admin());

create table if not exists public.feedback_votos (
  feedback_id bigint not null references public.feedback (id) on delete cascade,
  autor uuid not null default auth.uid() references auth.users (id) on delete cascade,
  creado timestamptz not null default now(),
  primary key (feedback_id, autor)
);
alter table public.feedback_votos enable row level security;

drop policy if exists "votos: los ven las cuentas" on public.feedback_votos;
create policy "votos: los ven las cuentas" on public.feedback_votos
  for select to authenticated using (true);
drop policy if exists "votos: cada uno el suyo" on public.feedback_votos;
create policy "votos: cada uno el suyo" on public.feedback_votos
  for insert to authenticated with check (autor = auth.uid());
drop policy if exists "votos: cada uno saca el suyo" on public.feedback_votos;
create policy "votos: cada uno saca el suyo" on public.feedback_votos
  for delete to authenticated using (autor = auth.uid());

-- ============================================================ límites anti-spam del feedback
-- Cada cuenta puede publicar hasta 10 mensajes y 30 respuestas cada 24 horas, con al
-- menos 15 segundos entre uno y otro. El registro de envíos no se puede leer ni borrar
-- desde la web (sin políticas), así que borrar y volver a publicar no saltea el límite.
-- Los administradores no tienen límite. La fecha "creado" la pone siempre la base.
create table if not exists public.feedback_envios (
  autor uuid not null references auth.users (id) on delete cascade,
  tabla text not null,
  creado timestamptz not null default now()
);
create index if not exists feedback_envios_autor on public.feedback_envios (autor, tabla, creado desc);
alter table public.feedback_envios enable row level security;

create or replace function public.limite_feedback()
returns trigger language plpgsql security definer set search_path = public as $$
declare
  tope int := case tg_table_name when 'feedback' then 10 else 30 end;
  n int;
  ultimo timestamptz;
begin
  new.creado := now();
  if public.es_admin() then return new; end if;
  select count(*), max(creado) into n, ultimo from public.feedback_envios
    where autor = auth.uid() and tabla = tg_table_name and creado > now() - interval '24 hours';
  if ultimo is not null and ultimo > now() - interval '15 seconds' then
    raise exception 'limite_feedback: espera' using errcode = 'P0001';
  end if;
  if n >= tope then
    raise exception 'limite_feedback: tope %', tope using errcode = 'P0001';
  end if;
  insert into public.feedback_envios (autor, tabla) values (auth.uid(), tg_table_name);
  delete from public.feedback_envios where creado < now() - interval '2 days';
  return new;
end $$;

drop trigger if exists limite_feedback on public.feedback;
create trigger limite_feedback before insert on public.feedback
  for each row execute function public.limite_feedback();
drop trigger if exists limite_feedback on public.feedback_respuestas;
create trigger limite_feedback before insert on public.feedback_respuestas
  for each row execute function public.limite_feedback();

-- ===========================================================================
-- PLANES: DESCARGAS POR DÍA (gratis) Y COLECCIONES (Premium)
-- Gratis: hasta 5 archivos por día en cada herramienta (el día de Argentina: se renueva
-- a las 00:00). Premium (pro) y admin: sin límite. El registro sólo lo escribe la función
-- (sin políticas de insert/delete), así que la web no lo puede borrar ni falsear.
-- ===========================================================================
create or replace function public.es_premium()
returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.perfiles where id = auth.uid() and rol in ('pro', 'admin'));
$$;

create or replace function public.herramienta_valida(h text)
returns boolean language sql immutable as $$
  select h in ('macetas', 'mate', 'sopa', 'topper', 'chapita', 'trofeo', 'banda', 'llaveros', 'medallas', 'logo');
$$;

create or replace function public.hoy_ar()
returns date language sql stable as $$
  select (now() at time zone 'America/Argentina/Buenos_Aires')::date;
$$;

create table if not exists public.descargas (
  autor uuid not null references auth.users (id) on delete cascade,
  herramienta text not null,
  dia date not null,
  creado timestamptz not null default now()
);
create index if not exists descargas_autor_dia on public.descargas (autor, herramienta, dia);
alter table public.descargas enable row level security;
drop policy if exists "descargas: cada uno ve las suyas" on public.descargas;
create policy "descargas: cada uno ve las suyas" on public.descargas
  for select to authenticated using (autor = auth.uid());

-- cuántas lleva hoy en esa herramienta y su límite (null = sin límite)
create or replace function public.cupo_descarga(h text)
returns json language plpgsql stable security definer set search_path = public as $$
declare n int;
begin
  if auth.uid() is null then raise exception 'sin_cuenta' using errcode = 'P0001'; end if;
  if not public.herramienta_valida(h) then raise exception 'herramienta_invalida' using errcode = 'P0001'; end if;
  select count(*) into n from public.descargas where autor = auth.uid() and herramienta = h and dia = public.hoy_ar();
  return json_build_object('usadas', n, 'limite', case when public.es_premium() then null else 5 end);
end $$;

-- anota una descarga; con la cuenta gratis, la sexta del día en esa herramienta no se anota
create or replace function public.registrar_descarga(h text)
returns json language plpgsql volatile security definer set search_path = public as $$
declare n int;
begin
  if auth.uid() is null then raise exception 'sin_cuenta' using errcode = 'P0001'; end if;
  if not public.herramienta_valida(h) then raise exception 'herramienta_invalida' using errcode = 'P0001'; end if;
  -- una cuenta a la vez (dos pestañas descargando juntas no se pasan del límite)
  perform pg_advisory_xact_lock(hashtext('descargas:' || auth.uid()::text));
  select count(*) into n from public.descargas where autor = auth.uid() and herramienta = h and dia = public.hoy_ar();
  if not public.es_premium() and n >= 5 then
    raise exception 'limite_descargas' using errcode = 'P0001';
  end if;
  insert into public.descargas (autor, herramienta, dia) values (auth.uid(), h, public.hoy_ar());
  delete from public.descargas where dia < public.hoy_ar() - 40;
  return json_build_object('usadas', n + 1, 'limite', case when public.es_premium() then null else 5 end);
end $$;

revoke all on function public.cupo_descarga(text) from public, anon;
revoke all on function public.registrar_descarga(text) from public, anon;
grant execute on function public.cupo_descarga(text) to authenticated;
grant execute on function public.registrar_descarga(text) to authenticated;

-- Colecciones (Premium): cada cuenta guarda hasta 5 diseños por herramienta (los valores
-- del generador, un nombre y una miniatura). Guardar es sólo Premium; ver y borrar los
-- propios se puede siempre (si alguien deja Premium, no pierde lo que guardó).
create table if not exists public.disenos (
  id bigint generated always as identity primary key,
  autor uuid not null default auth.uid() references auth.users (id) on delete cascade,
  herramienta text not null check (public.herramienta_valida(herramienta)),
  nombre text not null check (char_length(nombre) between 1 and 60),
  datos jsonb not null check (octet_length(datos::text) <= 65536),
  miniatura text not null default '' check (char_length(miniatura) <= 120000),
  creado timestamptz not null default now()
);
create index if not exists disenos_autor on public.disenos (autor, herramienta, creado desc);
alter table public.disenos enable row level security;

drop policy if exists "disenos: cada uno ve los suyos" on public.disenos;
create policy "disenos: cada uno ve los suyos" on public.disenos
  for select to authenticated using (autor = auth.uid());
drop policy if exists "disenos: guarda el premium" on public.disenos;
create policy "disenos: guarda el premium" on public.disenos
  for insert to authenticated with check (autor = auth.uid() and public.es_premium());
drop policy if exists "disenos: renombra el premium" on public.disenos;
create policy "disenos: renombra el premium" on public.disenos
  for update to authenticated using (autor = auth.uid() and public.es_premium())
  with check (autor = auth.uid() and public.es_premium());
drop policy if exists "disenos: cada uno borra los suyos" on public.disenos;
create policy "disenos: cada uno borra los suyos" on public.disenos
  for delete to authenticated using (autor = auth.uid());

create or replace function public.limite_disenos()
returns trigger language plpgsql security definer set search_path = public as $$
declare n int;
begin
  new.creado := now();
  perform pg_advisory_xact_lock(hashtext('disenos:' || new.autor::text));
  select count(*) into n from public.disenos where autor = new.autor and herramienta = new.herramienta;
  if n >= 5 then
    raise exception 'limite_disenos' using errcode = 'P0001';
  end if;
  return new;
end $$;
drop trigger if exists limite_disenos on public.disenos;
create trigger limite_disenos before insert on public.disenos
  for each row execute function public.limite_disenos();
-- al renombrar no se cambia de dueño, de herramienta ni de fecha
create or replace function public.disenos_fijos()
returns trigger language plpgsql as $$
begin
  new.autor := old.autor; new.herramienta := old.herramienta; new.creado := old.creado;
  return new;
end $$;
drop trigger if exists disenos_fijos on public.disenos;
create trigger disenos_fijos before update on public.disenos
  for each row execute function public.disenos_fijos();

-- ===========================================================================
-- MAKES: FOTOS DE LO QUE LA GENTE IMPRIMIÓ CON CADA GENERADOR
-- Las ve cualquiera (también sin cuenta). Las suben las cuentas, hasta 5 por día, a su
-- propia carpeta del bucket público "makes" (la web achica la foto y le saca los datos
-- EXIF, como la ubicación). Cada uno borra las suyas; el admin borra cualquiera.
-- Moderación: con 3 denuncias de cuentas distintas la foto se oculta sola hasta que el admin
-- la revise (la puede volver a mostrar o borrar).
-- ===========================================================================
create table if not exists public.makes (
  id bigint generated always as identity primary key,
  autor uuid not null default auth.uid() references auth.users (id) on delete cascade,
  nombre text not null check (char_length(nombre) between 1 and 60),
  avatar text not null default '' check (char_length(avatar) <= 40000),
  herramienta text not null check (public.herramienta_valida(herramienta)),
  foto text not null check (foto ~ '^[0-9a-f-]{36}/[0-9a-z_-]{8,64}\.jpg$'),
  miniatura text not null check (miniatura ~ '^[0-9a-f-]{36}/[0-9a-z_-]{8,64}\.jpg$'),
  texto text not null default '' check (char_length(texto) <= 300),
  impresora text not null default '' check (char_length(impresora) <= 60),
  denuncias int not null default 0,
  oculto boolean not null default false,
  creado timestamptz not null default now()
);
create index if not exists makes_herramienta on public.makes (herramienta, creado desc);
alter table public.makes enable row level security;

drop policy if exists "makes: las ve cualquiera" on public.makes;
create policy "makes: las ve cualquiera" on public.makes
  for select to anon, authenticated using (not oculto or autor = auth.uid() or public.es_admin());
drop policy if exists "makes: cada uno sube la suya" on public.makes;
create policy "makes: cada uno sube la suya" on public.makes
  for insert to authenticated with check (
    autor = auth.uid() and not oculto and denuncias = 0
    and split_part(foto, '/', 1) = auth.uid()::text and split_part(miniatura, '/', 1) = auth.uid()::text);
drop policy if exists "makes: el admin la oculta o la muestra" on public.makes;
create policy "makes: el admin la oculta o la muestra" on public.makes
  for update to authenticated using (public.es_admin()) with check (public.es_admin());
drop policy if exists "makes: borra el autor o el admin" on public.makes;
create policy "makes: borra el autor o el admin" on public.makes
  for delete to authenticated using (autor = auth.uid() or public.es_admin());

create table if not exists public.makes_envios (
  autor uuid not null references auth.users (id) on delete cascade,
  creado timestamptz not null default now()
);
create index if not exists makes_envios_autor on public.makes_envios (autor, creado desc);
alter table public.makes_envios enable row level security;

create or replace function public.limite_makes()
returns trigger language plpgsql security definer set search_path = public as $$
declare n int;
begin
  new.creado := now();
  new.denuncias := 0;
  new.oculto := false;
  if public.es_admin() then return new; end if;
  perform pg_advisory_xact_lock(hashtext('makes:' || auth.uid()::text));
  select count(*) into n from public.makes_envios where autor = auth.uid() and creado > now() - interval '24 hours';
  if n >= 5 then
    raise exception 'limite_makes' using errcode = 'P0001';
  end if;
  insert into public.makes_envios (autor) values (auth.uid());
  delete from public.makes_envios where creado < now() - interval '2 days';
  return new;
end $$;
drop trigger if exists limite_makes on public.makes;
create trigger limite_makes before insert on public.makes
  for each row execute function public.limite_makes();

-- denuncias: una por cuenta y por foto; a las 3 se oculta
create table if not exists public.makes_denuncias (
  make_id bigint not null references public.makes (id) on delete cascade,
  autor uuid not null default auth.uid() references auth.users (id) on delete cascade,
  creado timestamptz not null default now(),
  primary key (make_id, autor)
);
alter table public.makes_denuncias enable row level security;
drop policy if exists "denuncias: cada uno la suya" on public.makes_denuncias;
create policy "denuncias: cada uno la suya" on public.makes_denuncias
  for insert to authenticated with check (autor = auth.uid());
drop policy if exists "denuncias: el admin las ve" on public.makes_denuncias;
create policy "denuncias: el admin las ve" on public.makes_denuncias
  for select to authenticated using (autor = auth.uid() or public.es_admin());

create or replace function public.contar_denuncia()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  update public.makes set denuncias = denuncias + 1, oculto = oculto or denuncias + 1 >= 3
    where id = new.make_id;
  return new;
end $$;
drop trigger if exists contar_denuncia on public.makes_denuncias;
create trigger contar_denuncia after insert on public.makes_denuncias
  for each row execute function public.contar_denuncia();

-- el bucket de las fotos: público para ver; cada cuenta sube sólo a su carpeta (su id),
-- JPG de hasta 2 MB; borra el dueño o el admin
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
  values ('makes', 'makes', true, 2097152, array['image/jpeg'])
  on conflict (id) do update set public = true, file_size_limit = 2097152, allowed_mime_types = array['image/jpeg'];
drop policy if exists "makes: cada uno sube a su carpeta" on storage.objects;
create policy "makes: cada uno sube a su carpeta" on storage.objects
  for insert to authenticated with check (bucket_id = 'makes' and (storage.foldername(name))[1] = auth.uid()::text);
-- borrar un archivo pide poder verlo (Supabase: remove = SELECT + DELETE); las fotos son públicas
drop policy if exists "makes: se ven" on storage.objects;
create policy "makes: se ven" on storage.objects
  for select to anon, authenticated using (bucket_id = 'makes');
drop policy if exists "makes: borra el dueño o el admin" on storage.objects;
create policy "makes: borra el dueño o el admin" on storage.objects
  for delete to authenticated using (bucket_id = 'makes' and ((storage.foldername(name))[1] = auth.uid()::text or public.es_admin()));
