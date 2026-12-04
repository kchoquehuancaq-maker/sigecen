# SIGECEN – Sistema Integrado de Gestión y Validación de Cartografía Censal

![Pruebas](../../actions/workflows/pruebas.yml/badge.svg)

**Sistema en línea:** <https://sigecen.onrender.com>  (el primer acceso puede tardar alrededor de un minuto)

Plataforma web de **GeoCenso Consultora** que integra la gestión administrativa de los proyectos de consultoría con el control de calidad automático de la cartografía censal.

Proyecto de grado – Modalidad Buró · Carrera de Sistemas Informáticos · Instituto Técnico «CEC S.R.L.» · 2026
**Autora:** Katia Choquehuanca Quispe

## Funcionalidades

| Módulo | Qué hace |
|---|---|
| Seguridad | Inicio de sesión con bloqueo tras 5 intentos, roles (administrador, gerente, técnico SIG, cliente), bitácora |
| Administrativo | Clientes, proyectos, cotizaciones con PDF, hitos de pago y entregables |
| SIG | Carga de capas (GeoPackage, GeoJSON, Shapefile), 8 reglas de validación espacial (RV-01 a RV-08), revisión de errores, geocodificación de viviendas, visor de mapas |
| Reportes | Panel de control, reporte de calidad (HTML, PDF y Excel) y reporte financiero |
| Portal del cliente | Avance, hitos, reportes y descarga de entregables de su institución |

## Tecnologías

Python 3.12 · Django 5.1 + GeoDjango · PostgreSQL 16 + PostGIS 3.4 · GDAL/OGR · Gunicorn · WhiteNoise · ReportLab · openpyxl · Leaflet 1.9 · Bootstrap 5.3 · Chart.js 4.4 · Docker Compose

## Instalación rápida (Docker)

```bash
git clone https://github.com/kchoquehuancaq-maker/sigecen.git
cd sigecen
cp .env.example .env          # cambiar las claves
docker compose up -d --build
docker compose exec web python manage.py cargar_demo
```

Abrir <http://localhost:8000>. Usuarios de demostración (en la instalación local, contraseña `Sigecen2026!`):

| Usuario | Rol |
|---|---|
| admin | Administrador |
| kchoquehuanca | Gerente |
| tecnico | Técnico SIG |
| vbos, ins | Clientes |

> En el sistema publicado en internet la contraseña es distinta: se define con la variable `CLAVE_DEMO` en el hosting y se entrega en el Manual de Usuario.

## Publicación en internet (gratuita)

El sistema se publica en **Render** (aplicación web) con la base de datos en **Supabase** (PostgreSQL + PostGIS):

1. En Supabase, crear un proyecto y copiar la cadena de conexión **Session pooler** (botón *Connect*).
2. En Render, *New › Blueprint*, elegir este repositorio y pegar esa cadena en `DATABASE_URL`.
3. Al terminar el despliegue, el sistema queda en <https://sigecen.onrender.com> con los datos de demostración cargados.

El archivo `render.yaml` contiene la configuración. El detalle está en el Manual Técnico, capítulo 11.

## Pruebas

```bash
docker compose exec web python manage.py test -v 2
```

Diez casos de prueba automatizados (CP-01 a CP-08, CP-10, CP-12). En GitHub se ejecutan solos en cada envío (pestaña **Actions**).

## Estructura

```
sigecen/          configuración (settings, urls, wsgi)
seguridad/        login, roles, bitácora
administrativo/   clientes, proyectos, cotizaciones, hitos, entregables
sig/              capas, motor de validación (sig/sql/motor_validacion.sql), geocodificación, visor
reportes/         panel y reportes
portal/           portal del cliente
templates/        plantillas HTML
static/vendor/    Bootstrap, Leaflet y Chart.js (sin depender de internet)
datos_demo/       capas reales de Vanuatu y Rumania
```

La documentación completa está en el **Manual Técnico** y el **Manual de Usuario** que acompañan al proyecto.

## Datos

Las capas de `datos_demo/` provienen de proyectos censales reales y se usan solo con fines académicos y de demostración.
