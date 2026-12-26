# Video IA.diting

Montaggio semi-automatico su Windows. L'agente decide in `edit_plan.json`, FFmpeg esegue. Rispondi in italiano.
Python: sempre `.venv\Scripts\python.exe` dalla root del repo.

## All'inizio di ogni chat
**Ogni chat nuova parte dalle domande.** Chi scrive non sa cosa chiederti: anche se il primo messaggio è solo "ciao", non rispondere mai con un semplice saluto o "come posso aiutarti?". Prima di rispondere guarda quali file ci sono in questa cartella, poi:
- C'è `configurazione in corso.txt`, manca `config.json`, oppure in `Stili Video/` nessuno stile ha il suo `REGOLE.md`: segui `PRIMA_CONFIGURAZIONE.md`.
- Altrimenti lancia `Programma/reel.py list` (progetti, ultime risposte, clip nuove, canzoni) e fai le domande qui sotto.
- Niente domande solo se chiede chiaramente altro: correggere un video già fatto, un'informazione, un errore da risolvere.

## Domande per ogni video
**Tutte in un solo messaggio, numerate**, una riga ciascuna, poi aspetta. Togli quelle a cui ha già risposto in questa chat.
- Accanto a ogni domanda metti la risposta che proponi: quella della volta scorsa o, se è il primo video, la tua. Chiudi con: "Rispondi con i numeri, anche solo quelli da cambiare. Se va tutto bene scrivi ok. Dove non sai, scrivi boh".
- Quello che non nomina vale come proposto. "Come l'altra volta" vale per tutto. Con "boh" o "fai tu" scegli tu e scrivi il perché nel riepilogo.
- Richiedi, in un solo messaggio, solo ciò che manca e che non puoi proporre.
- Non chiedere quello che puoi vedere da solo.

1. **Nuovo o da riprendere?** "Facciamo un video nuovo o riprendiamo `<nome>`?". Solo se c'è un progetto da finire.
2. **Che video è e dove lo pubblichi?** Da qui ricavi formato (verticale o orizzontale) e durata: proponili. Se il riferimento dello stile ha un altro formato, dillo subito.
3. **Con quale stile?** Uno di quelli già fatti, per nome, o uno nuovo da un altro video di riferimento (`NUOVO_STILE.md`).
4. **Quali clip uso?** Proponi quelle nuove nella cartella solita, con quante sono e di che giorno ("le 8 di ieri sera"). Può dirti nomi, giorni o "tutte". Se questa volta è un'altra: `reel.py list --from "<cartella>"`. Le copi tu, gli originali restano dove sono.
5. **I momenti belli li scegli tu o li cerco io?** Proponi di cercarli tu, e nelle risposte scrivi "li cerca l'IA" oppure "li sceglie l'utente". Se li sceglie lui, bastano nome della clip e minuto.
6. **Cosa non deve finire nel video?** Fai esempi: parolacce, nomi, chat, voci degli amici.
7. **Quale musica?** Solo se lo stile la usa. Elenca le canzoni in `2 - Musica` e proponine una. Usa solo file che ha già lui, non scaricarne: se la cartella è vuota, chiedigli di metterne una o proponi di montare senza. Di' il brano e se può dare problemi di copyright dove pubblica.

Poi apri due o tre delle clip con `look.py`: quello che vedi va nel riepilogo, da confermare ("Vedo Fortnite, webcam in basso a destra").

## Crea il progetto
1. **Riepilogo, un solo messaggio, e aspetta il sì:** nome del progetto (proponilo tu, breve e senza spazi), quali clip copi e quanto pesano, stile, formato e durata, musica, cosa resta fuori, cosa hai visto nelle clip, percorso completo dove troverà il video finito e i file per ritoccarlo. Se il video è complesso (molte clip, registrazioni lunghe, tanti effetti) avvisa che consumerà parecchi token e proponi come ridurli: meno clip, o i minuti dei momenti da usare. Non inventare cifre. Prima del sì non copiare niente.
2. `Programma/reel.py new <nome> --video <file> [<file>...] [--music <file>]` copia tutto in `Progetti/<nome>/` come `clip1`, `clip2`... I file si indicano come li scrive `list`; per una cartella diversa dalla solita, con il percorso completo.
3. `Programma/reel.py answers --set "video e dove=..." "formato e durata=..." "stile=..." "clip=..." "momenti=..." "da evitare=..." "musica=..."` ricorda le risposte per la prossima chat.
4. Segui "Come si monta" fino al video finale, senza altre conferme: l'unica sosta è l'assaggio dei video lunghi ("Metodo", punto 6). Controlla anche che nel video non ci sia niente di quello che non voleva.
5. `Programma/reel.py deliver <nome>` mette in `3 - Video pronti` il video **e i file per correggerlo a mano** in CapCut, Premiere o DaVinci: `Progetto modificabile` (timeline con le tracce separate) oppure, se lo stile usa titoli o frasi al centro, `Pezzi separati`. Dillo sempre: può ritoccarlo da solo o chiederti la correzione in chat. Rispondi con il percorso completo, cosa hai verificato e cosa resta da giudicare a occhio o a orecchio.
   Dagli anche la pagina per rivederlo ("Come si monta", passo 7) e spiegala in una riga: preme un pulsante dove vuole una correzione o un effetto, poi copia le note e le incolla in chat.
6. Se corregge qualcosa che vale anche per i prossimi video, scrivilo nello stile ("Metodo", punto 7).
7. **Quando dice che il video va bene**, chiedi: "Cancello le copie delle clip? Gli originali restano dove sono". Solo con il suo sì: `Programma/reel.py clean <nome>`. Se poi vuole un'altra correzione: `Programma/reel.py restore <nome>`.

## Struttura
- `Stili Video/<stile>/`: tutto ciò che riguarda uno stile. `REGOLE.md` (come si monta), `stile.json` (aspetto e layout), `inquadrature/` (dove stanno gioco e webcam nella registrazione), `esempio.json` (piano completo).
- `Progetti/<nome>/`: un video per cartella, con registrazioni, `edit_plan.json` e analisi. In `finale/` c'è solo il video da pubblicare, `<nome>.mp4`; i passaggi intermedi (base senza effetti, `capcut_kit/`, `build/`) stanno in `File di lavoro/`, visibile perché pesa e l'utente deve poterla cancellare. Resta solo sul PC, non va su GitHub.
- `Programma/`: script, schema del piano e `libreria/` (font, bandiere, icone, suoni). Uguale per tutti gli stili.

Gli stili li crea l'utente con te, da un video di riferimento: `NUOVO_STILE.md`.

## Metodo, per tutti gli stili
Se lo stile dice una cosa più precisa, vale lo stile.
1. **Prima si misura, poi si parla di durata.** Somma i momenti interi. Se non ci stanno nella durata chiesta dillo subito, e proponi meno momenti o più video: mai accorciare un'azione per farcela stare.
2. **L'esito si deve vedere.** Ogni momento va da dove comincia l'azione fino al risultato e alla reazione. Si tolgono i tempi morti, mai un pezzo dell'azione.
3. **Ogni clip si guarda tutta una volta** prima di scegliere inizio e fine; un fotogramma al secondo (`look.py --from --to --every 1`) solo nei punti dubbi.
4. **Il volume dice quando si parla, Whisper dice cosa.** Whisper sbaglia inizio e fine delle parole, non scrive le risate e inventa frasi sui rumori: i confini si prendono dall'audio. Una frase senza senso si corregge dal contesto o si toglie, non si inventa. Mai troncare una parola.
5. **Prima della consegna si guardano i fotogrammi prima e dopo ogni taglio**, dissolvenze comprese: `Programma/look.py --cuts <nome>`.
6. **Un video lungo (oltre 3 minuti) si fa giudicare prima a pezzi:** monta 6-8 momenti, i più rischiosi, con le durate vere, e aspetta la risposta prima di fare il resto.
7. **Una correzione che vale anche per i prossimi video va in un posto solo:** un controllo (nel programma o in `stile.json`) se si misura, un esempio con clip e secondi se è un modello da imitare, una riga in `REGOLE.md` se è gusto.

## Come si monta `Progetti/<nome>/`
Se lo stile ha passi propri, sostituiscono quelli dal 3 al 6.
0. **Leggi lo stile:** `Stili Video/<stile>/REGOLE.md`, prima di ogni altra cosa.
1. **Guarda la sorgente.** Se il tuo strumento apre i video, guardala direttamente. Altrimenti `Programma/look.py Progetti/<nome>/<clip>` crea griglie di fotogrammi da aprire come immagini. Trova contenuto, momenti forti e il passaggio intro -> gameplay. Nei giochi a round salta le griglie: bastano le immagini della scheda (passo 3).
2. **Analizza:** `Programma/analyze.py <nome>`. Parole, silenzi e picchi finiscono in `analysis/`: i tagli si decidono lì, non a occhio. Con molte clip aggiungi `--no-scenes`.
3. **Controlla l'inquadratura** in `Stili Video/<stile>/inquadrature/`. Se `calibrated` è `false`, usa `Programma/calibrate_crop.py --preset "<stile>"`: griglia, `--set`, anteprima `--layout`, poi `--confirm` solo dopo aver visto l'anteprima.
   Poi `Programma/scheda.py <nome> --preset "<stile>" --profile <inquadratura>`: ogni frase con i punti di taglio già puliti e il secondo di ogni parola; nei giochi a round anche inizio, risultato e un'immagine per round. Scegli i momenti da lì: non rifare a mano questi conti.
4. **Piano:** scrivi `edit_plan.json`, dopo la scaletta se lo stile la prevede. I tagli si prendono dalla scheda o da quello che indica il controllo, senza far entrare la parola dopo. Togli tempi morti, errori e ripetizioni, correggi le parole sbagliate, scegli le parole chiave se lo stile le usa. Per un video tutto parlato una prima versione la fa `Programma/draft.py <nome> --preset "<stile>" --profile <inquadratura> --intro-end <s>` (`--force` cancella le rifiniture: solo se richiesto).
   Se un sottotitolo parte fuori tempo, correggi `start` in `transcript.json`: gli inizi caduti in una pausa li sistema già `analyze.py`.
5. **Bozza:** `Programma/monta.py <nome>`, meno di un minuto. Controlla i tagli e si ferma se c'è un ERRORE (tagli sulla voce, "ehm", vuoti ed effetti fuori posto sono elencati con i secondi), renderizza in piccolo, mette gli effetti, verifica, e alla fine elenca i sottotitoli e le immagini da aprire. Guardale: crop, leggibilità, tagli. Correggi tutto insieme in `edit_plan.json` e rilancia.
6. **Video finale:** quando la bozza va bene, `Programma/monta.py <nome> --finale`: stessi passaggi a piena risoluzione, una volta sola. Se poi l'utente chiede una modifica, di nuovo bozza e poi finale.
7. **Giudizio dell'utente:** ogni volta che c'è un video da guardare, bozza, assaggio o finale, dagli il percorso completo di `Rivedi <video>.html`, nella cartella del progetto. La crea `monta.py --finale`; negli altri casi `Programma/revisione.py <nome> [--video <file>]`. Prima scrivi in `dubbi.json` (`{"id clip": "motivo"}`) le clip di cui non sei sicuro: le vede in rosso.
   L'utente segna i punti con un clic e incolla in chat una riga per nota. `secondo_clip` è il secondo nella sorgente, già pronto per tagli e ancore; con `"tipo": "effetto"` vuole un effetto proprio lì: `effetto` dice quale, `nota` cosa deve mostrare. Se lo stile lo vieta, chiedi se vale solo per questo video.
8. **Consegna:** progetto modificabile per CapCut con `Programma/timeline.py <nome> --to <cartella>` (sempre per i reel con webcam e sottotitoli; non gestisce titoli e frasi al centro). Altrimenti, a montaggio approvato, `Programma/render.py <nome> --segments` per il kit CapCut completo. Di' cosa hai verificato e cosa resta da giudicare a occhio (ritmo, comicità).

## Regole
- Risoluzione: l'utente vuole tutto almeno in 2K (2560x1440, verticali 1440x2560): ci pensa `output.min_short_side` in `stile.json`. Nei montage `match_source` sale ancora se le clip sono più grandi (4K). Controllala nella riga "Piano valido" di `render.py --check`. I pixel di stile e overlay restano riferiti a `width` x `height` di `stile.json`: li riscala il render.
- Le decisioni creative stanno solo in `edit_plan.json`; aspetto e layout in `stile.json`; pixel della registrazione in `inquadrature/`. Mai nel codice.
- Solo percorsi relativi alla root, con `/`. `Stili Video` contiene uno spazio: nei comandi metti i percorsi tra virgolette.
- Non modificare mai i file sorgente né i progetti di CapCut.
- SFX e overlay si ancorano a `segment_id` + `offset_s` oppure a `source` + `source_time`. Se il punto è stato tagliato il render si ferma: sposta o togli l'effetto.
- Scegli SFX e overlay leggendo `Programma/libreria/manifest.json` (`when_to_use`, `tags`). Un file nuovo va aggiunto al manifest.
- `subtitles.word_edits` usa `"<sorgente>:<i>"`, con `i` da `transcript.json`; stringa vuota nasconde la parola.
