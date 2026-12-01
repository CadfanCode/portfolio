# Skipper voice takes

Raw recordings of the skipper's lines, one file per line, named by its id:

| File | Line |
| --- | --- |
| `ahoy.*` | Ahoy! Have you seen SkepparKlar? ... |
| `licence.*` | Oi! You there! Still sailing without a licence? ... |
| `learned.*` | I learned everything I know on SkepparKlar. ... |
| `courses.*` | Förarintyg, Kustskepparintyg, VHF... |
| `landlubber.*` | Ok, suit yourself landlubber! Sail safe! |

Any of `wav m4a mp3 ogg flac aac webm opus` works. Then run:

    npm run skipper:voice

It trims the silence, levels to -16 LUFS and writes mono AAC (64 kbps) to
`src/skipper/voice/<id>.m4a`, then prints a table of every clip with its length and
size. Aim for 60 KB or less per clip. A take with an unknown id fails the run.

A line with no clip simply has no voice and no speaker button. Commit the processed
`.m4a`; the raw takes can stay out of the repo if they are large.
