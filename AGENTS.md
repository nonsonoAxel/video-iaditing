# video-ai-studio

Montaggio semi-automatico su Windows. L'agente decide in `edit_plan.json`, FFmpeg esegue. Rispondi in italiano.
Python: sempre `.venv\Scripts\python.exe` dalla root del repo.

## Struttura
- `Stili Video/<stile>/`: tutto ciò che riguarda uno stile. `REGOLE.md` (come si monta), `stile.json` (aspetto e layout), `inquadrature/` (dove stanno gioco e webcam nella registrazione), `esempio.json` (piano completo).
- `Progetti/<nome>/`: un video per cartella, con registrazioni, `edit_plan.json` e analisi. In `finale/` c'è solo il video da pubblicare, `<nome>.mp4`; i passaggi intermedi (base senza effetti, `capcut_kit/`, `build/`) stanno in `File di lavoro/`, visibile perché pesa e l'utente deve poterla cancellare. Resta solo sul PC, non va su GitHub.
- `Programma/`: script, schema del piano e `libreria/` (font, bandiere, icone, suoni). Uguale per tutti gli stili.

Gli stili li crea l'utente con te, da un video di riferimento: `NUOVO_STILE.md`.

## All'inizio di ogni chat
Se manca `config.json`, oppure in `Stili Video/` non c'è nessuno stile, prima di qualsiasi altra cosa segui `PRIMA_CONFIGURAZIONE.md`, anche se l'utente ha scritto solo "ciao" o ha già chiesto un montaggio.

## Quando l'utente chiede un video
1. **Stile:** se ce n'è più d'uno e non lo ha detto, chiedi quale. Se manda un video da imitare, crea lo stile con `NUOVO_STILE.md`.
2. `Programma/reel.py list` mostra clip e canzoni disponibili. Se non è chiaro quali usare, chiedilo; se ha detto di fare da solo, guardale e scegli tu.
3. Chiedi in un solo messaggio quello che manca: musica, momenti da tenere o togliere, durata.
4. `Programma/reel.py new <nome> --video <file> [<file>...] [--music <file>]` copia tutto in `Progetti/<nome>/` come `clip1`, `clip2`... Nome breve, senza spazi. I file si indicano come li scrive `list`.
5. Segui "Come si monta" fino alla verifica, senza altre conferme.
6. `Programma/reel.py deliver <nome>` mette il video, e il progetto per CapCut se possibile, in `3 - Video pronti`. Rispondi con il percorso completo, cosa hai verificato e cosa resta da giudicare a occhio o a orecchio.
7. Se l'utente corregge qualcosa che vale anche per i prossimi video, scrivilo nelle `REGOLE.md` dello stile.

## Come si monta `Progetti/<nome>/`
0. **Leggi lo stile:** `Stili Video/<stile>/REGOLE.md`, prima di ogni altra cosa.
1. **Guarda la sorgente.** Se il tuo strumento apre i video, guardala direttamente. Altrimenti `Programma/look.py Progetti/<nome>/<clip>` crea griglie di fotogrammi da aprire come immagini. Trova contenuto, momenti forti e il passaggio intro -> gameplay (restringi con `--from --to --every`).
2. **Analizza:** `Programma/analyze.py <nome>`. Per i confini di taglio e sottotitoli valgono parole, silenzi e picchi in `analysis/`, non l'occhio. Con molte clip aggiungi `--no-scenes`.
3. **Controlla l'inquadratura** in `Stili Video/<stile>/inquadrature/`. Se `calibrated` è `false`, usa `Programma/calibrate_crop.py --preset "<stile>"`: griglia, `--set`, anteprima `--layout`, poi `--confirm` solo dopo aver visto l'anteprima.
4. **Bozza:** `Programma/draft.py <nome> --preset "<stile>" --profile <inquadratura> --intro-end <s>`. Poi rifinisci `edit_plan.json`: togli tempi morti, errori e ripetizioni, correggi le parole sbagliate, scegli le parole chiave.
   Prima del render lancia `Programma/verify.py <nome> --cuts`: elenca i tagli che cadono sulla voce. Le fini parola di Whisper arrivano spesso in anticipo: porta `end` al punto quieto indicato, senza far entrare la parola dopo. Anche gli inizi possono cadere nel silenzio prima della voce: se un sottotitolo parte fuori tempo, correggi `start` in `transcript.json`.
5. **Renderizza:** `Programma/render.py <nome>`.
6. **Verifica:** `Programma/verify.py <nome>`, poi `Programma/look.py Progetti/<nome>/finale/<nome>.mp4` e `Programma/look.py --cuts <nome>`. Controlla crop, leggibilità e tagli. Se qualcosa non va, correggi `edit_plan.json` e rilancia solo render e verifica.
7. **Consegna:** progetto modificabile per CapCut con `Programma/timeline.py <nome> --to <cartella>` (sempre per i reel con webcam e sottotitoli; non gestisce titoli e frasi al centro). Altrimenti, a montaggio approvato, `Programma/render.py <nome> --segments` per il kit CapCut completo. Di' cosa hai verificato e cosa resta da giudicare a occhio (ritmo, comicità).

## Regole
- Risoluzione: l'utente vuole tutto almeno in 2K (2560x1440, verticali 1440x2560): ci pensa `output.min_short_side` in `stile.json`. Nei montage `match_source` sale ancora se le clip sono più grandi (4K). Controllala nella riga "Piano valido" di `render.py --check`. I pixel di stile e overlay restano riferiti a `width` x `height` di `stile.json`: li riscala il render.
- Le decisioni creative stanno solo in `edit_plan.json`; aspetto e layout in `stile.json`; pixel della registrazione in `inquadrature/`. Mai nel codice.
- Solo percorsi relativi alla root, con `/`. `Stili Video` contiene uno spazio: nei comandi metti i percorsi tra virgolette.
- Non modificare mai i file sorgente né i progetti di CapCut.
- `draft.py --force` cancella le rifiniture: usalo solo se richiesto.
- SFX e overlay si ancorano a `segment_id` + `offset_s` oppure a `source` + `source_time`. Se il punto è stato tagliato il render si ferma: sposta o togli l'effetto.
- Scegli SFX e overlay leggendo `Programma/libreria/manifest.json` (`when_to_use`, `tags`). Un file nuovo va aggiunto al manifest.
- `subtitles.word_edits` usa `"<sorgente>:<i>"`, con `i` da `transcript.json`; stringa vuota nasconde la parola.
