# Eval results (sample data)

**Lookup accuracy: 100%** (25/25)

| Category | Correct |
| --- | --- |
| Registered (title only) | 2/2 |
| Registered | 4/4 |
| Registered (ambiguous) | 1/1 |
| Edge case: pre-1978 | 1/1 |
| Public domain | 5/5 |
| Synthetic | 5/5 |
| Near-miss | 2/2 |
| Spelling variant | 1/1 |
| Non-Latin script | 1/1 |
| Released outside US | 1/1 |
| Non-Latin script (Hangul) | 1/1 |
| Non-Latin script (kana) | 1/1 |

## Native-script name matching (R19)

| Script | Correct |
| --- | --- |
| Devanagari | 10/10 |
| Tamil | 10/10 |
| Hangul | 10/10 |
| Japanese kana | 10/10 |

Two-country check (R16): 4/4 gold songs released abroad got their home society.

## Reviewer's 12 test cases: 12/12 as expected

| Case | Song | Writers | Year | Live app before | Now | Warning | OK |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C01 | Sweet Child O' Mine | Axl Rose; Slash; Izzy Stradlin; Duff McKagan; Steven Adler | 1987 | Registered | registered (writer_confirmed) | no | yes |
| C02 | Smells Like Teen Spirit | Kurt Cobain; Krist Novoselic; Dave Grohl | 1991 | Registered | registered (writer_confirmed) | no | yes |
| C03 | Ｔａｋｅ Ｏｎ Ｍｅ | Morten Harket | - | Registered | registered (writer_confirmed) | no | yes |
| C04 | Every Breath You Take | Sting | - | Registered, but the text underneath said possible match | registered (writer_confirmed) | no | yes |
| C05 | Like a Prayer | Cyndi Lauper | 1989 | Possible match, please confirm | possible_match (writer_mismatch) | no | yes |
| C06 | Waterfalls | Whitney Houston | 1995 | Possible match, please confirm | possible_match (writer_mismatch) | no | yes |
| C07 | Don't Stop Believin' | Nancy Perry | - | Registered | possible_match (writer_mismatch) | no | yes |
| C08 | Eye of the Tiger | Tony Tiger | - | Registered | possible_match (writer_mismatch) | no | yes |
| C09 | Every Breath You Take | (blank) | - | Accepted without any warning | possible_match (no_writer) | yes | yes |
| C10 | Wonderwall | Noel Gallagher | 1930 | Public domain (US) | registered (writer_confirmed) | yes | yes |
| C11 | Sweet Dreems (Are Made of This) | Annie Lennox | - | No registration found, then "Consider registering" | possible_match (near_title) | no | yes |
| C12 | Creep (Acoustic) | Thom Yorke | - | No registration found, then "Consider registering" | registered (writer_confirmed) | no | yes |

Coach mode: template. Guardrail problems: 0
