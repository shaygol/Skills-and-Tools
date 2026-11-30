# Israel Railways: stations and direct lines

Generic data, the same for every user. Read by `scripts/rail_reach.py` once, at setup, to find the
cities a user can reach from home by a direct train (no change). Source: the Wikipedia pages
"Israel Railways" and "Rail transport in Israel", read 2026-11-29. Lines and stops change: check
https://www.rail.co.il/en before relying on a line, and update this file when it is out of date.

## Stations (city: stations)
- Nahariya: Nahariya @33.00495,35.09883
- Akko: Akko @32.92810,35.08280
- Karmiel: Karmiel @32.92392,35.29714
- Ahihud: Ahihud @32.91173,35.17344
- Afula: Afula @32.62156,35.29523
- Beit She'an: Beit She'an @32.51620,35.48830
- Migdal HaEmek: Migdal HaEmek–Kfar Baruch @32.64721,35.20945
- Yokneam: Yokneam–Kfar Yehoshua @32.68104,35.12577
- Kiryat Motzkin: Kiryat Motzkin @32.83296,35.06992
- Haifa: Kiryat Haim @32.82481,35.06427; Hutzot HaMifratz @32.80940,35.05442; HaMifratz Central @32.79389,35.03694; Haifa Center–HaShmona @32.82230,34.99736; Haifa–Bat Galim @32.83034,34.98176; Haifa–Hof HaCarmel @32.79351,34.95746
- Atlit: Atlit @32.69276,34.94022
- Binyamina: Binyamina @32.51455,34.94963
- Caesarea: Caesarea–Pardes Hanna @32.48526,34.95417
- Hadera: Hadera–West @32.43838,34.89934
- Netanya: Netanya @32.31995,34.86933; Netanya–Sapir @32.27967,34.86551
- Beit Yehoshua: Beit Yehoshua @32.26260,34.86023
- Herzliya: Herzliya @32.16389,34.83139
- Ra'anana: Ra'anana–West @32.17998,34.85084; Ra'anana–South @32.17265,34.88660
- Hod HaSharon: Hod HaSharon–Sokolov @32.17000,34.90201
- Kfar Saba: Kfar Saba–Nordau @32.16750,34.91639
- Rosh HaAyin: Rosh HaAyin–North @32.12056,34.93444
- Petah Tikva: Petah Tikva–Segula @32.11189,34.90103; Petah Tikva–Kiryat Aryeh @32.10625,34.86284
- Bnei Brak: Bnei Brak–Ramat HaHayal @32.10289,34.83055
- Tel Aviv: Tel Aviv–University @32.10371,34.80461; Tel Aviv–Savidor Center @32.08424,34.79831; Tel Aviv–HaShalom @32.07356,34.79316; Tel Aviv–HaHagana @32.05415,34.78480
- Holon: Holon Junction @32.03704,34.77641; Holon–Wolfson @32.03531,34.75969
- Bat Yam: Bat Yam–Yoseftal @32.01461,34.76198; Bat Yam–Komemiyut @32.00083,34.75944
- Ben Gurion Airport: Ben Gurion Airport @32.00040,34.87048
- Kfar Chabad: Kfar Chabad @31.99290,34.85332
- Lod: Lod @31.94583,34.87556; Lod–Ganei Aviv @31.96695,34.87866
- Ramla: Ramla @31.92922,34.87673
- Modi'in: Paatei Modi'in @31.89361,34.96083; Modi'in–Center @31.90107,35.00575
- Beit Shemesh: Beit Shemesh @31.75743,34.99087
- Jerusalem: Jerusalem–Yitzhak Navon @31.78815,35.20280
- Rishon LeZion: Rishon LeZion–Moshe Dayan @31.98778,34.75750; Rishon LeZion–HaRishonim @31.94888,34.80202
- Be'er Ya'akov: Be'er Ya'akov @31.93246,34.83057
- Rehovot: Rehovot @31.90889,34.80639
- Yavne: Yavne–West @31.89118,34.73122; Yavne–East @31.86134,34.74389
- Mazkeret Batya: Mazkeret Batya @31.84214,34.85631
- Ashdod: Ashdod–Ad Halom @31.77394,34.66624
- Ashkelon: Ashkelon @31.67593,34.60449
- Sderot: Sderot @31.51580,34.58720
- Netivot: Netivot @31.41075,34.57171
- Ofakim: Ofakim @31.32151,34.63423
- Kiryat Mal'akhi: Kiryat Mal'akhi–Yoav @31.74691,34.82251
- Kiryat Gat: Kiryat Gat @31.60315,34.77793
- Lehavim: Lehavim–Rahat @31.36982,34.79816
- Be'er Sheva: Be'er Sheva–North @31.26180,34.80920; Be'er Sheva–Center @31.24308,34.79838
- Dimona: Dimona @31.07000,35.01070

## Lines (cities in order; a direct train runs between any two cities on one line)

Only the lines the sources list with their stops. Other lines (for example to Jerusalem, Modi'in,
Hod HaSharon or Petah Tikva) are not listed yet: add them from rail.co.il when a user's home city
needs them. Whether Binyamina–Ashkelon trains run on to Be'er Sheva is not confirmed.
- Nahariya–Be'er Sheva: Nahariya > Akko > Kiryat Motzkin > Haifa > Tel Aviv > Lod > Ramla > Mazkeret Batya > Kiryat Mal'akhi > Kiryat Gat > Lehavim > Be'er Sheva
- Karmiel–Be'er Sheva: Karmiel > Ahihud > Akko > Kiryat Motzkin > Haifa > Hadera > Tel Aviv > Lod > Kiryat Gat > Be'er Sheva
- Lod–Be'er Sheva: Lod > Ramla > Mazkeret Batya > Kiryat Mal'akhi > Kiryat Gat > Lehavim > Be'er Sheva
- Ashkelon–Be'er Sheva: Ashkelon > Sderot > Netivot > Ofakim > Be'er Sheva
- Be'er Sheva–Dimona: Be'er Sheva > Dimona
- Binyamina–Ashkelon: Binyamina > Caesarea > Hadera > Netanya > Herzliya > Tel Aviv > Lod > Be'er Ya'akov > Rehovot > Yavne > Ashdod > Ashkelon
