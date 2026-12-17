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
