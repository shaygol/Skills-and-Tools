# Israel Railways: stations and direct lines

Generic data, the same for every user. Read by `scripts/rail_reach.py` once, at setup, to find the
cities a user can reach from home by a direct train (no change). Source: the Wikipedia pages
"Israel Railways" and "Rail transport in Israel", read 2026-11-29. Lines and stops change: check
https://www.rail.co.il/en before relying on a line, and update this file when it is out of date.

## Stations (city: stations)
- Nahariya: Nahariya
- Akko: Akko
- Karmiel: Karmiel
- Ahihud: Ahihud
- Afula: Afula
- Beit She'an: Beit She'an
- Migdal HaEmek: Migdal HaEmek–Kfar Baruch
- Yokneam: Yokneam–Kfar Yehoshua
- Kiryat Motzkin: Kiryat Motzkin
- Haifa: Kiryat Haim; Hutzot HaMifratz; HaMifratz Central; Haifa Center–HaShmona; Haifa–Bat Galim; Haifa–Hof HaCarmel
- Atlit: Atlit
- Binyamina: Binyamina
- Caesarea: Caesarea–Pardes Hanna
- Hadera: Hadera–West
- Netanya: Netanya; Netanya–Sapir
- Beit Yehoshua: Beit Yehoshua
- Herzliya: Herzliya
- Ra'anana: Ra'anana–West; Ra'anana–South
- Hod HaSharon: Hod HaSharon–Sokolov
- Kfar Saba: Kfar Saba–Nordau
- Rosh HaAyin: Rosh HaAyin–North
- Petah Tikva: Petah Tikva–Segula; Petah Tikva–Kiryat Aryeh
- Bnei Brak: Bnei Brak–Ramat HaHayal
- Tel Aviv: Tel Aviv–University; Tel Aviv–Savidor Center; Tel Aviv–HaShalom; Tel Aviv–HaHagana
- Holon: Holon Junction; Holon–Wolfson
- Bat Yam: Bat Yam–Yoseftal; Bat Yam–Komemiyut
- Ben Gurion Airport: Ben Gurion Airport
- Kfar Chabad: Kfar Chabad
- Lod: Lod; Lod–Ganei Aviv
- Ramla: Ramla
- Modi'in: Paatei Modi'in; Modi'in–Center
- Beit Shemesh: Beit Shemesh
- Jerusalem: Jerusalem–Yitzhak Navon
- Rishon LeZion: Rishon LeZion–Moshe Dayan; Rishon LeZion–HaRishonim
- Be'er Ya'akov: Be'er Ya'akov
- Rehovot: Rehovot
- Yavne: Yavne–West; Yavne–East
- Mazkeret Batya: Mazkeret Batya
- Ashdod: Ashdod–Ad Halom
- Ashkelon: Ashkelon
- Sderot: Sderot
- Netivot: Netivot
- Ofakim: Ofakim
- Kiryat Mal'akhi: Kiryat Mal'akhi–Yoav
- Kiryat Gat: Kiryat Gat
- Lehavim: Lehavim–Rahat
- Be'er Sheva: Be'er Sheva–North; Be'er Sheva–Center
- Dimona: Dimona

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
