# RJ45 Wiring

The same pins on the DB25 adapter board (`kicad/dbrjadapter`) and on the station and trunk boards (J7A101, J7B101). Colors are T568B.

| Pin | Color | Jack 1–4 | Jack 5–8 | Line boards | Adapter |
|:---:|---|:---:|:---:|:---:|:---:|
| 1 | white/orange | 1 | 5 | tip | + (hot) |
| 2 | orange | 1 | 5 | ring | − (cold) |
| 3 | white/green | 2 | 6 | tip | + (hot) |
| 4 | blue | 3 | 7 | ring | − (cold) |
| 5 | white/blue | 3 | 7 | tip | + (hot) |
| 6 | green | 2 | 6 | ring | − (cold) |
| 7 | white/brown | 4 | 8 | tip | + (hot) |
| 8 | brown | 4 | 8 | ring | − (cold) |
| Shield | | | | ground | DB25 grounds |

The jack columns give the station, trunk or audio channel, numbered 1–8 on its own board. The striped wire is always tip, or +.

**Do not cross-connect the two kinds.** The line boards' jacks carry the telephone line and ringing, 141V peak. The adapter's jacks carry audio only.
