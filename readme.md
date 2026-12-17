# ComparaLuz

Comparador visual e interactivo de tarifas eléctricas en España (tarifa doméstica **2.0TD**) pensado para viviendas con **autoconsumo fotovoltaico**, **excedentes** y soporte tanto de **compensación simplificada (RD 244/2019)** como de **Batería Virtual (BV)**.

## Características principales

- **Lectura directa del inversor (`.xlsx` / `.csv`)**: interpreta los contadores diarios acumulativos (`Daily imported energy (kWh)` y `Daily exported energy (kWh)`), calcula los incrementos reales por tramo horario y soporta el cambio de hora (DST) y días parciales.
- **Periodos 2.0TD automáticos**: clasifica automáticamente en **P1 (Punta)**, **P2 (Llano)** y **P3 (Valle)** incluyendo fines de semana y **festivos nacionales de España**.
- **Comparativa completa**: compara tu compañía actual (`actual: true`) frente a otras tarifas configuradas en `config.yaml`, mostrando compra de energía, potencia contratada (P1 + P2), excedentes compensados, saldo de Batería Virtual y diferencia en € y %.
- **Vistas flexibles**: consulta por **Día**, **Rango de días** o **Mes natural** con gráficas interactivas (**Apache ECharts**) y toggle global **Con impuestos / Sin impuestos** (IEE + IVA configurables).
- **Carga local y web**: lee automáticamente `data/` y `config.yaml` al arrancar y permite subir o recargar archivos directamente desde la interfaz web.

## Instalación y ejecución

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

Abre en tu navegador: `http://127.0.0.1:5000`

Variables de entorno opcionales: `HOST` (por defecto `127.0.0.1`), `PORT` (por defecto `5000`) y `DEBUG` (`false`).

## Configuración (`config.yaml`)

```yaml
contrato:
  potencia_p1_kw: 3.3
  potencia_p2_kw: 3.3

impuestos:
  iee_porcentaje: 5.11269632
  iva_porcentaje: 21.0

companias:
  - nombre: "Mi Compañía Actual"
    actual: true
    unidad_potencia: dia          # "dia" (€/kW·día) o "ano" (€/kW·año)
    potencia_p1: 0.089
    potencia_p2: 0.025
    energia_p1: 0.165
    energia_p2: 0.125
    energia_p3: 0.085
    precio_excedentes: 0.070
    tipo_excedentes: fijo         # "fijo" (por defecto) o "omie" (cuarto-horario 15 min)
    fee_excedentes: 0.0           # margen €/kWh restado al precio OMIE (si tipo_excedentes: omie)
    suelo_excedentes_cero: true   # evita precios negativos en cuartos de hora OMIE
    compensacion_sin_tope: true   # true = Batería Virtual, false = tope RD 244/2019
```

Si alguna tarifa usa `tipo_excedentes: omie`, ComparaLuz descarga automáticamente los ficheros públicos cuarto-horarios de OMIE (`marginalpdbc`) para las fechas de `data/` y los guarda en `data/omie_cache/` para que funcionen offline y de forma instantánea en siguientes ejecuciones.

## Cómo añadir archivos de consumo

Coloca uno o varios archivos `.xlsx` o `.csv` exportados por el inversor dentro de la carpeta `data/` y pulsa **Archivos y Config → ↻ Recargar carpeta local**, o súbelos directamente mediante arrastrar y soltar desde la web.

## Tests

```bash
.venv/bin/pytest -v
```

## Despliegue con Docker y en la nube

El proyecto incluye `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `render.yaml` y `.env.example`.

### 1. Docker / Docker Compose (local o VPS)

```bash
cp .env.example .env
# Opcional: define APP_PASSWORD en .env para proteger el acceso con usuario/contraseña
docker compose up -d --build
```

La imagen ejecuta **Gunicorn** (`1` worker con `4` hilos para compartir los datos cargados en memoria), expone el puerto `5000` y monta `./data` y `./config.yaml` como volúmenes para no incluir tus consumos personales dentro de la imagen.

### 2. Despliegue gratuito en la nube (Render)

1. Sube el repositorio a GitHub/GitLab (`.gitignore` ya excluye `data/*.xlsx`, `data/*.csv`, `data/omie_cache/` y `.env`).
2. En [Render](https://render.com) crea un nuevo **Blueprint** apuntando a tu repositorio: detectará automáticamente `render.yaml` (`runtime: docker`, `plan: free`, `healthCheckPath: /health`).
3. Cuando Render te pida las variables de entorno, introduce `APP_USER` y `APP_PASSWORD` para que la app no quede abierta sin contraseña en Internet.
4. Abre la URL pública generada y sube tu `.xlsx`/`.csv` desde **Archivos y Config**.

> **Nota sobre planes gratuitos**: en Render Free el servicio entra en reposo tras 15 minutos sin tráfico (~30–50 s en despertar) y el disco es efímero (si el contenedor se reinicia, tendrás que volver a subir el `.xlsx` desde la web). Para tener disco persistente 24/7 gratis puedes usar un VPS de **Oracle Cloud Always Free** con `docker compose up -d`, o exponer el contenedor de tu casa de forma segura con **Cloudflare Tunnel** / **Tailscale**.
