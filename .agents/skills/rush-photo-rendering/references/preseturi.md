# Puncte de pornire pentru preseturi foto

Aceste valori sunt reglaje interne propuse pentru proba vizuală. Păstrează tokenurile de contract agreate. Folosește orientare corectă și RGB sRGB, apoi o ordine fixă de ajustare: culoare, contrast, saturație, luminozitate. Factorul Pillow 1,00 este neutru. Aplică factorii pe imagine înaintea logo-ului și textului.

| Preset | Culoare | Contrast | Saturație | Luminozitate |
|---|---|---:|---:|---:|
| Stage Contrast | Echilibru neutru, păstrează lumina de scenă | 1,12 | 1,06 | 1,00 |
| 35mm Analog | Încălzire discretă a tonurilor medii, cu efect zero la alb și negru | 0,94 | 0,90 | 1,02 |
| Clean Editorial | Neutru, păstrează nuanțele pielii | 1,03 | 0,98 | 1,02 |
| Noir Backstage | Gri neutru din luminanță, cu detaliu în umbre | 1,07 | 0,00 | 1,00 |

Pentru încălzire, o LUT per canal poate ajusta fiecare valoare de intrare `x` cu un profil `4 * (x / 255) * (1 - x / 255)`: cel mult +4 niveluri roșu și −4 albastru la mijloc, cu rotunjire și clamp în 0–255. Păstrează verdele. Folosește aceleași valori pentru toate slide-urile după ce echipa validează aspectul. Compară cadrele înainte și după pe lumini colorate, portrete și zone întunecate. Scade reglajul presetului dacă degradează tonurile pielii sau pierde detalii.
