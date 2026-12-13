# Nổ Cái Bùm 2026 Map

Map, bilingual event schedule and travel info for **Nổ Cái Bùm 2026 – Miền Nước Lợ**, an arts festival in Bến Tre and Trà Vinh, 25 Dec 2026 – 1 Jan 2027.

**Live site:** https://yesctrl.github.io/ncb/ (GitHub Pages)  
**Also on Vercel:** https://ncb-sandy.vercel.app

| File | What it is |
|---|---|
| `index.html` | The whole site: map, event schedule (Vietnamese and English), river crossings, and the Travel info tab (transport contacts, ferry hours, packing tips, with an English / Tiếng Việt switch). Uses Leaflet 1.9.4 from cdnjs. |
| `basemap.json` | Rivers, roads and coastline drawn on the map, from OpenStreetMap. |
| `LICENSE` | MIT licence for the code. |

The schedule comes from the festival's draft info package and may change; check times and venues with the organisers. Small river ferries change hours and sometimes stop running.

---

## Updating the site

### Where the information comes from

The official source is the organisers' info package sheet:
https://docs.google.com/spreadsheets/d/1neq-x2o3h7hONuaqTAYSpPcslo3kgpGRRNBaQJLrm14/edit?gid=654342595

| Sheet tab | Goes to | On the site |
|---|---|---|
| `Giới thiệu` (rows 19–74) | `events` | Event schedule tab, and the event lists on the map |
| `Lưu ý` | `travel.tips` | Travel info → Travel tips and what to pack |
| `Di chuyển` | `travel.transport` | Travel info → Getting there and around |
| `Di chuyển đường thuỷ (Bến Tre)` | `travel.ferries` and `ferries` | Travel info → River ferries, and the ferry pins on the map |

The English wording (`en` fields) comes from the English version of the same package, whose rows line up one-to-one with the Vietnamese sheet.

**Never copy** the sheet's internal columns to the site: `Đã có info?` and `NOTES` are organiser to-dos, not visitor information.

### Where the data lives

All the site's content is in one block near the top of `index.html`:

```html
<script id="data" type="application/json">
{
 "venues": [...],
 "ferries": [...],
 "events": [...],
 "crossings": [...],
 "travel": {...}
}
</script>
```

It is plain JSON. Edit it, keep it valid, and the page redraws from it. You don't need to touch the page code for content changes.

### Event fields

```json
{
 "day": "2026-12-26",
 "time": "09:00",
 "title": ["bên lở bên bồi"],
 "en": "Erosion and Accretion (Bên lở bên bồi)",
 "type": "Talk",
 "venue": "Sân Chim Vàm Hồ",
 "venue_en": "Vàm Hồ Bird Sanctuary",
 "v": "sanchim",
 "access": "Registration · max 25 people",
 "host": "Ba con tôm",
 "note": ""
}
```

| Field | Meaning |
|---|---|
| `day` | `YYYY-MM-DD`, or `all1` for "every day 25–28 Dec" and `all2` for "every day 29 Dec – 1 Jan". |
| `time` | Shown as written: `09:00`, `10:00-14:00`, `Morning`, `All day`, `Time TBC`. Events are sorted by this within a day. |
| `title` | Vietnamese title. The first item is the main title; any extra items show as smaller lines under it. |
| `en` | English title. Leave it out, or make it the same as the Vietnamese, to show only one line. |
| `type` | One of `Activity`, `Closing`, `Display`, `Exhibition`, `Opening`, `Performance`, `Play`, `Screening`, `Talk`, `Tour`, `Workshop`. |
| `venue`, `venue_en` | Venue in Vietnamese, and in English if it differs. Use `Venue TBA` when unknown. |
| `v` | The `id` of a pin in `venues`, so the event gets a "Map" button and appears in that pin's popup. Use `""` for no pin. |
| `access` | E.g. `Open to all`, `Registration · max 20 people`. |
| `host` | Host or organiser. |
| `note` | A short warning shown in bold, e.g. `May be rescheduled`. Use `""` for none. |

### Venue pins

```json
{ "id": "sanchim", "name": "Sân Chim Vàm Hồ", "area": "batri", "lat": 10.158125, "lng": 106.6154931 }
```

`area` sets the pin colour: `city` (Bến Tre city), `batri` (Ba Tri), `mocay` (Mỏ Cày & Cồn Ốc), `travinh` (Trà Vinh), `hub` (bus station). To get coordinates, right-click the place in Google Maps and click the numbers at the top of the menu to copy them (latitude first).

### Common changes

- **A time or venue changed:** find the event by its title and edit `time` or `venue` / `venue_en`.
- **A new event:** copy an event from the same day, paste it after it (mind the commas between `{...}` blocks), and edit every field.
- **An event cancelled:** delete its `{...}` block and the comma before or after it.
- **A venue confirmed for a "TBA" event:** set `venue`, `venue_en`, and `v` if it has a pin (add a pin to `venues` first if it doesn't).
- **Ferry hours changed:** edit `hours` in both `travel.ferries` (Travel info tab, `vi` and `en`) and `ferries` (map popups).

### Publishing a change

1. Edit `index.html`, either on GitHub (open the file, click the pencil) or in a local copy.
2. Check the JSON is still valid. One missing comma or quote leaves the page blank. Paste the block into a JSON checker such as https://jsonlint.com, or locally run:
   ```sh
   python -c "import re,json;s=open('index.html',encoding='utf-8').read();json.loads(re.search(r'id=\"data\" type=\"application/json\">(.*?)</script>',s,re.S).group(1).replace(r'<\\/','</'));print('JSON OK')"
   ```
3. Preview locally (optional): `python -m http.server 8000` in this folder, then open http://localhost:8000.
4. Commit to `main`. GitHub Pages republishes automatically, usually within a minute or two.
5. Update the Vercel copy: it redeploys by itself on each push once the Vercel GitHub app has access to this repo. Until then, run `vercel deploy --prod` from a checkout linked to the `ncb` Vercel project.

Inside the JSON, write `<\/` instead of `</` if text ever contains a closing tag. Ordinary text, accents and emoji need no escaping.

### The basemap

`basemap.json` was generated from OpenStreetMap (water, coastline, motorway to secondary roads, ferry routes, and Bến Tre city streets) for the area 9.80–10.32° N, 106.26–106.74° E. It doesn't need updating for schedule changes. Don't edit it by hand.

---

## License

The code in this repository is released under the [MIT License](LICENSE).

The festival name, branding, programme and venue information belong to the Nổ Cái Bùm organisers and are not covered by the MIT License. Rivers, roads and coastline are © OpenStreetMap contributors, available under the [Open Database License (ODbL)](https://www.openstreetmap.org/copyright).
