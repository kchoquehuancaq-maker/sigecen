FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends gdal-bin libgdal-dev libgeos-dev binutils libproj-dev postgresql-client \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

EXPOSE 8000
# PORT y WEB_CONCURRENCY los define el hosting (Render); en la Mac se usan 8000 y 3.
# Con CARGAR_DEMO=1 se cargan los datos de demostración la primera vez, en segundo plano.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py collectstatic --noinput -v0 && (if [ \"$CARGAR_DEMO\" = 1 ]; then python manage.py cargar_demo --si-vacia --muestra-viviendas & fi) && (if [ -n \"$CLAVE_DEMO\" ]; then python manage.py claves_demo; fi) && gunicorn sigecen.wsgi --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-3} --timeout 600"]
