# SIGECEN – Sistema Integrado de Gestión y Validación de Cartografía Censal

Plataforma web de **GeoCenso Consultora** que reúne la gestión administrativa de los
proyectos (clientes, cotizaciones, hitos de pago, entregables) y el control de calidad
automático de la cartografía censal (carga de capas, reglas RV-01 a RV-08, geocodificación,
visor de mapas, reportes y portal del cliente).

Tecnologías: Python 3.12 · Django 5.1 + GeoDjango · PostgreSQL 16 + PostGIS 3.4 · GDAL ·
Leaflet · Bootstrap 5 · Chart.js · ReportLab · Docker.

---

## 1. Instalación en la MacBook (con Docker Desktop)

Requisitos: Docker Desktop abierto (ícono de la ballena en verde) y unos 3 GB libres.

```bash
# 1. Descomprimir el proyecto y entrar en la carpeta
cd ~/Proyectos/sigecen

# 2. Crear el archivo de configuración y cambiar las claves
cp .env.example .env
open -e .env

# 3. Construir e iniciar (la primera vez tarda varios minutos)
docker compose up -d --build
docker compose ps            # «db» y «web» deben aparecer como «running»/«healthy»

# 4. Cargar los datos de demostración (Vanuatu y Rumania)
docker compose exec web python manage.py cargar_demo
```

Abra **http://localhost:8000** en Safari o Chrome.

**Opcional: viviendas de Bucarest (772 985 puntos).** Copie `bucarest_puntos.gpkg`
(está en `Documentos/05 Datos TRABAJOS/10 RUMANIA/05 CONSULTAS/`) a la carpeta
`datos_externos/` del proyecto y ejecute, en lugar del paso 4:

```bash
docker compose exec web python manage.py cargar_demo --viviendas datos_externos/bucarest_puntos.gpkg
```

### Usuarios de demostración (instalación local, contraseña: `Sigecen2026!`)

| Usuario | Rol | Qué ve |
|---|---|---|
| `admin` | Administrador | Todo, más usuarios, reglas y bitácora |
| `kchoquehuanca` | Gerente / Jefe de proyecto | Panel, clientes, proyectos, cotizaciones, SIG, reportes |
| `tecnico` | Técnico SIG | Capas, validación, errores, visor, geocodificación |
| `vbos` | Cliente (Vanuatu) | Solo el portal con sus proyectos |
| `ins` | Cliente (Rumania) | Solo el portal con sus proyectos |

Cambie las contraseñas desde «Usuarios y roles» antes de mostrar el sistema a terceros.

---

## 2. Pruebas

```bash
# Pruebas automatizadas CP-01 a CP-08, CP-10 y CP-12 (crea una base de prueba temporal)
docker compose exec web python manage.py test -v 2

# CP-08 con datos reales: 25 errores sembrados en la capa de Vanuatu
docker compose exec web python manage.py prueba_cp08
```

Tome una captura de la salida de ambos comandos para el capítulo V y los anexos.

---

## 3. Guion para las capturas de pantalla (Anexo C)

Con **Cmd + Shift + 4** seleccione el área a capturar.

1. **Inicio de sesión:** http://localhost:8000. Para CP-02, ingrese 5 veces una clave errónea y capture el mensaje de bloqueo.
2. **Panel de control** (`kchoquehuanca`): indicadores, avance de proyectos y gráfico de errores.
3. **Clientes** y **Proyectos**, y la **ficha de un proyecto** con sus pestañas.
4. **Cotización**: pestaña Cotizaciones → *PDF* (captura de la propuesta generada).
5. **Hitos de pago**: marque uno como pagado.
6. **Cargar capa**: suba `datos_demo/vanuatu_eas_original.geojson` (campo del código `ea2016`, formato `^[0-9]{6}$`). Para CP-06, suba `datos_demo/prueba_cp06_sin_prj.zip` (Shapefile sin `.prj`) y capture el rechazo.
7. **Validación**: elija la capa, marque las reglas y ejecute. Capture el resultado (resumen por regla y tiempos).
8. **Visor de mapas**: errores en color sobre OpenStreetMap o la imagen satelital. Haga clic en un error de la lista para acercarse.
9. **Revisar error**: marque uno como «Corregido» y otro como «Excepción justificada» con su observación.
10. **Marcar capa como validada** (cuando no queden errores pendientes) y luego **Aprobar**.
11. **Reporte de calidad** en PDF y Excel, y **Reporte financiero**.
12. **Geocodificación** (si cargó las viviendas de Bucarest).
13. **Portal del cliente** (usuario `vbos`): avance, hitos, entregables y reporte de calidad.
14. **Bitácora** (usuario `admin`): registro de todas las acciones anteriores.
15. **QGIS**: nueva conexión PostGIS (localhost, puerto **5433**, base `sigecen`, usuario y clave del `.env`). Abra `sig_area_empadronamiento` y `sig_error_validacion`.

---

## 4. Estructura del proyecto

```
sigecen/          configuración (settings, urls)
seguridad/        inicio de sesión con bloqueo, roles, bitácora
administrativo/   clientes, proyectos, cotizaciones (PDF), hitos, entregables
sig/              capas, motor de validación (sig/sql/motor_validacion.sql), geocodificación, visor
reportes/         panel de control, reportes de calidad y financiero (PDF/Excel)
portal/           portal del cliente
templates/        pantallas (HTML)
static/           estilos y librerías (Bootstrap, Leaflet, Chart.js) sin depender de internet
datos_demo/       capas reales de Vanuatu y Rumania
```

Las geometrías se muestran en EPSG:4326, pero las reglas se calculan sobre la geometría
original (`geom_nativa`) cuando la capa viene en un sistema proyectado, como Stereo70 en
Rumania. Si se valida después de reproyectar, los bordes largos se curvan y aparecen
cientos de solapes falsos de 1 a 10 m².

## 5. Problemas frecuentes

| Problema | Solución |
|---|---|
| `port is already allocated` (8000 o 5433) | Cierre el otro programa o cambie el puerto izquierdo en `docker-compose.yml` |
| El mapa se ve gris | Falta conexión a internet para el mapa base; las capas igual se dibujan |
| Olvidé una contraseña | `docker compose exec web python manage.py changepassword USUARIO` |
| Empezar de cero | `docker compose down -v` (borra la base) y repetir la instalación |
| Ver errores del servidor | `docker compose logs -f web` |
