# TennisMyLife wrong player IDs: reviewed rows

Checked 2026-12-30 and approved by the owner the same day. Section A is applied by
`tennis_elo_row_corrections.csv` and B by `tennis_elo_identities.csv`, both in
`api/app/ingest/data/`. Line numbers refer to the 2026-12-30 files.

TennisMyLife rewrote its files between our 2026-12-28 and 2026-12-30 downloads. The
players' names stayed right, but these rows now carry another player's ID. "Correct
ID" is what the same match had in our 2026-12-28 copy.

## A. Correct one row at a time (17)

Rows 1 to 16 are in `2025_challenger.csv`; row 17 is in `2025.csv`.

| # | Line | Event and round | Player | Match | Wrong ID (its owner) | Correct ID |
|---|---|---|---|---|---|---|
| 1 | 321 | Oeiras 3, R32 | Pedro Araujo | beat Jan Choinski 7-6(7) 6-4 | `G09C` (Marek Gengel) | `A0ES` |
| 2 | 331 | Oeiras 3, R16 | Pedro Araujo | lost to Liam Draxl 6-1 6-2 | `KI48` (Ergi Kirkin) | `A0ES` |
| 3 | 5036 | Lisbon, R32 | Pedro Araujo | lost to Henrique Rocha 6-4 6-3 | `Z419` (Bernabe Zapata Miralles) | `A0ES` |
| 4 | 752 | Brazzaville, R32 | Dinko Dinev | beat Paterne Mamata 5-7 6-1 6-2 | `BI23` (Liam Broady) | `D0HS` |
| 5 | 764 | Brazzaville, R16 | Dinko Dinev | beat Maxime Chazal 6-4 6-4 | `SL28` (Jan-Lennard Struff) | `D0HS` |
| 6 | 772 | Brazzaville, QF | Dinko Dinev | beat Eliakim Coulibaly 3-6 6-3 6-4 | `SL28` (Jan-Lennard Struff) | `D0HS` |
| 7 | 774 | Brazzaville, SF | Dinko Dinev | lost to Geoffrey Blancaneaux 6-1 6-2 | `B0LN` (Adrien Burdet) | `D0HS` |
| 8 | 747 | Brazzaville, R32 | Kryce-Didier Momo-Kassa | lost to Max Houkes 6-0 6-0 | `K926` (Mikhail Kukushkin) | `MK13` |
| 9 | 750 | Brazzaville, R32 | Nicholas Alan Van Aken | lost to Andrej Martin 6-0 6-0 | `M0IF` (Francesco Maestrelli) | `V0IY` |
| 10 | 3266 | Cary, R32 | Hoyoung Roh | lost to Alexis Galarneau 7-6(2) 7-6(1) | `V0DG` (Quinn Vandecasteele) | `R0J1` |
| 11 | 6141 | Champaign, R32 | Hoyoung Roh | lost to Murphy Cassone 6-0 6-2 | `K0A3` (Patrick Kypson) | `R0J1` |
| 12 | 6146 | Champaign, R32 | Taym Al Azmeh | beat Sasha Colleu 6-2 6-7(5) 6-1 | `C0BH` (Clement Chidekh) | `A0HM` |
| 13 | 6156 | Champaign, R16 | Taym Al Azmeh | beat Andres Martin 6-4 7-5 | `GB93` (Norbert Gombos) | `A0HM` |
| 14 | 6164 | Champaign, QF | Taym Al Azmeh | lost to Kenta Miyoshi 7-5 6-2 | `M0SE` (Maxim Mrva) | `A0HM` |
| 15 | 6150 | Champaign, R32 | Adam Jilly | beat Keegan Smith 6-4 6-2 | `P0CT` (Francesco Passaro) | `J0EI` |
| 16 | 6159 | Champaign, R16 | Adam Jilly | lost to Alex Martinez 6-3 6-2 | `K0K5` (Jonas Kucera) | `J0EI` |
| 17 | 348 | Davis Cup KAZ v PAK, RR | Ahmad Nael Qureshi | lost to Denis Yevseyev 6-0 6-0 | `Q019` (Aisam-Ul-Haq Qureshi) | `213705` |

Rows 8, 9 and 17 never blocked the job, because those players have no local record.
They would have quietly put a 6-0 6-0 loss on Kukushkin, Maestrelli and Aisam Qureshi.

**Other evidence**

- The same `2025_challenger.csv` gives several event players a different country and
  ranking from one round to the next, so the fault is in the provider's rewrite.
- Implied birth dates in rows 4 to 7 (Dinev), 12 (Al Azmeh) and 15 (Jilly) match our
  `players` rows within a day. The ID owners are 2 to 14 years older.
- Rows 13, 14 and 16 also carry the ID owner's age,
  so there the 2026-12-28 copy is the evidence.

## B. Link one ID to another (Miguel Tobon, 20 rows)

All 20 of his `T133` rows, in 13 events of 2025, had `T0I3` on 2026-12-28. `T133` appeared
nowhere in that copy.

- Both IDs imply a birth date of 2006-06-18 or 06-19 and country COL.
- The two IDs never appear in the same event.
- ATP pages list `T133` as an older Miguel Tobon, reported born in 1968, who cannot have
  played these matches.

**Applied:** one verified alias, `T133` to `T0I3`, in `tennis_elo_identities.csv`.

## Changes that look legitimate

The same rewrite gave 14 WTA players new IDs, moved Thomas Setodji from `133933` to
`SY42`, and respelled some names. None causes a conflict, so no change is proposed.

## Test of these corrections

An in-memory dry run on the 2026-12-30 files with A and B applied: 0 conflicts, 0
ambiguous players, 2,070 rated (2,068 in the last good run, 2026-12-28).
