# METAR/TAF Decoder CLI

Una herramienta de línea de comandos para decodificar reportes meteorológicos aeronáuticos METAR y TAF.

## Descripción
Parser en Python que convierte reportes METAR y TAF en formato legible y estructurado. Ideal para aviadores, planificadores de vuelo y entusiados de la aviación.

## Características
- Decodifica reportes METAR (Meteorological Aviation Report)
- Decodifica reportes TAF (Terminal Aerodrome Forecast)
- Soporte para códigos ICAO de aeropuertos
- Salida en formato legible, JSON o tabla
- Sin dependencias externas (pure Python)

## Instalación
```bash
# Clonar el repositorio
git clone https://github.com/TuliEscobar/meteor-taf-decoder.git

# Entrar al directorio
cd meteor-taf-decoder

# Instalar dependencias (ninguna requerida extraña)
pip install -r requirements.txt
```

## Uso
```bash
# Decodificar un METAR
python main.py "METAR KJFK 091853Z 25015G20KT 10SM FEW020 SCT150 23/12 A3012" --icao KJFK

# Decodificar un TAF
python main.py "TAF KJFK 090600Z 0912/1012 25015KT 10SM SCT020" --icao KJFK

# Salida JSON
python main.py "METAR KJFK 091853Z 25015G20KT 10SM FEW020" --icao KJFK --output json
```

## Ejemplo
```
$ python main.py "METAR KMIA 211800Z 21007KT 10SM FEW025 SCT030 28/22 A3005"
METAR Report for KMIA (Miami International)
Time: 211800Z (18:00 UTC, 21st day)
Wind: 210 at 07 knots
Visibility: 10 statute miles
Clouds: FEW025 (2500 ft), SCT030 (3000 ft)
Temperature: 28°C / Dew point: 22°C
Altimeter: 30.05 inHg (A3005)
```
