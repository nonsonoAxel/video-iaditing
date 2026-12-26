# Video IA.diting

Montaggio semi-automatico su Windows. L'agente decide in `edit_plan.json`, FFmpeg esegue. Rispondi in italiano.
Python: sempre `.venv\Scripts\python.exe` dalla root del repo.

## All'inizio di ogni chat
**Ogni chat nuova parte dalle domande.** Chi scrive non sa cosa chiederti: anche se il primo messaggio è solo "ciao", non rispondere mai con un semplice saluto o "come posso aiutarti?". Prima di rispondere guarda quali file ci sono in questa cartella, poi:
- C'è `configurazione in corso.txt` o manca `config.json`: segui `PRIMA_CONFIGURAZIONE.md`.
- Altrimenti lancia `Programma/reel.py list` (progetti, stili, ultime risposte, clip nuove, canzoni) e fai le "Domande per ogni video". Le canzoni stanno in `2 - Musica`; se le clip questa volta sono altrove: `reel.py list --from "<cartella>"`.
- **Non c'è ancora nessuno stile:** è il primo video. Nella domanda 2 chiedi anche: "Mandami un video da imitare, il file o il link: cosa ti piace di più?". È l'unica risposta che non puoi proporre tu, e senza non si monta. Serve **un video preciso**: se manda un canale, una playlist o una diretta di ore, chiedi quale video. Se non ne ha uno, aiutalo a cercarlo chiedendo quali canali gli piacciono, ma non inventare uno stile al suo posto. Poi segui `NUOVO_STILE.md`, come per ogni stile nuovo.
- Niente domande solo se chiede chiaramente altro: correggere un video già fatto, un'informazione, un errore da risolvere.

Avute le risposte, apri due o tre delle clip con `look.py`: quello che vedi va nel riepilogo, da confermare ("Vedo Fortnite, webcam in basso a destra").

## Crea il progetto
1. **Riepilogo, un solo messaggio, e aspetta il sì:** nome del progetto (proponilo tu, breve e senza spazi), quali clip copi e quanto pesano, stile, formato e durata, musica, cosa resta fuori, cosa hai visto nelle clip, cosa riprendi dal video da imitare se lo stile è nuovo, percorso completo dove troverà il video finito e i file per ritoccarlo. Se il video è complesso (molte clip, registrazioni lunghe, tanti effetti) avvisa che consumerà parecchi token e proponi come ridurli: meno clip, o i minuti dei momenti da usare. Non inventare cifre. Prima del sì non copiare niente.
2. `Programma/reel.py new <nome> --video <file> [<file>...] [--music <file>]` copia tutto in `Progetti/<nome>/` come `clip1`, `clip2`... I file si indicano come li scrive `list`; per una cartella diversa dalla solita, con il percorso completo.
3. `Programma/reel.py answers --set "video e dove=..." "formato e durata=..." "stile=..." "clip=..." "momenti=..." "tono=..." "musica=..." "da evitare=..."` ricorda le risposte per la prossima chat.
4. Segui "Come si monta" fino al video finale. Durante il montaggio le soste sono due: la revisione dei tagli in CapCut, obbligatoria, prima di musica ed effetti (passo 4), e l'assaggio dei video lunghi ("Metodo", punto 6). Controlla anche che nel video non ci sia niente di quello che non voleva.
5. `Programma/reel.py deliver <nome>`, al posto del passo 8 di "Come si monta", mette in `3 - Video pronti` il video **e i file per correggerlo a mano** in CapCut, Premiere o DaVinci: `Progetto modificabile` (timeline con le tracce separate) oppure, se lo stile usa titoli o frasi al centro, `Pezzi separati`. Dillo sempre: può ritoccarlo da solo o chiederti la correzione in chat. Rispondi con il percorso completo, cosa hai verificato e cosa resta da giudicare a occhio o a orecchio.
   Le correzioni le scrive in chat, con i minuti. Se rifai il video, riconsegna.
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

## Domande per ogni video
Prima di montare un video nuovo, **un solo messaggio con le domande numerate, sei al massimo**, una riga ciascuna, poi aspetta.
- Accanto a ogni domanda metti la risposta che proponi, così può rispondere solo "ok": quella della volta scorsa o, se non c'è, la tua. Chiudi con: "Rispondi con i numeri, anche solo quelli da cambiare. Se va tutto bene scrivi ok. Dove non sai, scrivi boh".
- **Non chiedere** quello che ha già scritto ("un highlight per YouTube" dice già che video è e dove va), quello che puoi vedere da solo (inquadratura, apertura e finale già registrati, gioco) e quello che è sempre uguale: risoluzione, dove consegni, tagli rivisti in CapCut.
- Quello che non nomina vale come proposto. "Come l'altra volta" vale per tutto. Con "boh" o "fai tu" scegli tu e di' il perché in una riga.
- Richiedi, in un solo messaggio, solo ciò che manca e che non puoi proporre. Un file che non trovi al primo colpo, come la canzone, chiedilo subito: non cercarlo in tutto il PC.

1. **Quali clip uso?** Proponi quelle nuove, con quante sono e di che giorno ("le 8 di ieri sera"); se sono troppe per la durata, le più recenti. Se non ne vedi, chiedi la cartella. Gli originali restano dove sono.
2. **Che video è, dove lo pubblichi e quanto dura?** Proponi tutto insieme: "highlight per YouTube, 40 secondi, nel tuo stile solito". Se di stili ce n'è più d'uno di' quale useresti; per averne uno nuovo gli basta mandare un video da imitare.
3. **I momenti li cerco io?** Se li sceglie lui bastano nome della clip e minuto.
4. **Che tono vuoi?** Divertente, serio, solo giocate; pochi o tanti effetti. Proponi quello dello stile.
5. **Quale musica?** Solo se lo stile la usa. Proponi un file che ha già e di' se può dare problemi di copyright dove pubblica; se non ce n'è, chiedi di metterne uno nella cartella delle clip o proponi di montare senza.
6. **Cosa deve restare fuori?** Parolacce, nomi, chat, voci degli amici. Proponi "niente".

Se c'è un progetto da finire, prima di tutto: "Riprendiamo `<nome>` o ne facciamo uno nuovo?". La riga "Domande" di `REGOLE.md`, se c'è, cambia qualcuna di queste per quello stile.

## Come si monta `Progetti/<nome>/`
Se lo stile ha passi propri, sostituiscono quelli dal 3 al 6.
0. **Leggi lo stile,** `Stili Video/<stile>/REGOLE.md`, e fai le "Domande per ogni video", se non le hai già fatte.
1. **Guarda la sorgente.** Se il tuo strumento apre i video, guardala direttamente. Altrimenti `Programma/look.py Progetti/<nome>/<clip>` crea griglie di fotogrammi da aprire come immagini. Trova contenuto, momenti forti e il passaggio intro -> gameplay. Nei giochi a round salta le griglie: bastano le immagini della scheda (passo 3).
2. **Analizza:** `Programma/analyze.py <nome>`. Parole, silenzi e picchi finiscono in `analysis/`: i tagli si decidono lì, non a occhio. Con molte clip aggiungi `--no-scenes`.
3. **Controlla l'inquadratura** in `Stili Video/<stile>/inquadrature/`. Se `calibrated` è `false`, usa `Programma/calibrate_crop.py --preset "<stile>"`: griglia, `--set`, anteprima `--layout`, poi `--confirm` solo dopo aver visto l'anteprima.
   Poi `Programma/scheda.py <nome> --preset "<stile>" --profile <inquadratura>`: ogni frase con i punti di taglio già puliti e il secondo di ogni parola; nei giochi a round anche inizio, risultato e un'immagine per round. Scegli i momenti da lì: non rifare a mano questi conti.
4. **Tagli:** scrivi `edit_plan.json` con i soli pezzi, dopo la scaletta se lo stile la prevede. I tagli si prendono dalla scheda o da quello che indica il controllo, senza far entrare la parola dopo. Togli tempi morti, errori e ripetizioni. Per un video tutto parlato una prima versione la fa `Programma/draft.py <nome> --preset "<stile>" --profile <inquadratura> --intro-end <s>` (`--force` cancella le rifiniture: solo se richiesto).
   **Poi l'utente li rivede in CapCut, prima di musica, sottotitoli ed effetti. È obbligatorio, in ogni stile e per ogni video:** anche con "fai tu", anche se i momenti li ha scelti lui, di nuovo dopo una prova o un assaggio. Il programma non va avanti finché non sono passati da lì. Spostare un taglio dopo manda fuori posto tutto quello che c'è sopra.
   - `Programma/capcut.py <nome> [<video>] --manda` crea un file con le sole clip e il loro audio. Digli: progetto nuovo in CapCut, Importa > Timeline, trascinalo, tasto destro > Annulla clip composta. Può accorciare, allungare, dividere, spostare e togliere; un testo sulla timeline è una richiesta in quel punto. Poi chiude il progetto e scrive "fatto", anche se non ha cambiato niente. Se CapCut non c'è, fallo installare (`winget install ByteDance.CapCut`) e aprire una volta.
   - `--leggi` sempre, qualunque cosa risponda, anche "ok": rimette i tagli nel piano e annota che li ha visti; `--prova` li dice soltanto. Se dice che non trova il progetto, l'utente non l'ha ancora aperto o chiuso: chiediglielo, non aggirarlo. Riferisci gli AVVISI (per esempio un taglio che toglie l'esito) e aspetta la risposta prima di andare avanti. I progetti di CapCut si leggono soltanto.
   - I tagli approvati non si toccano più, salvo pochi decimi per non troncare una parola: se lo fai, dillo.
   **Sui tagli approvati** aggiungi al piano musica, effetti e parole chiave, se lo stile le usa, e correggi le parole sbagliate.
   Se un sottotitolo parte fuori tempo, correggi `start` in `transcript.json`: gli inizi caduti in una pausa li sistema già `analyze.py`.
5. **Bozza:** `Programma/monta.py <nome>`, meno di un minuto. Prima elenca, con i secondi, cosa non va nel piano. Effetti e frasi fuori posto, o oltre i limiti dello stile, sono ERRORI e fermano il render. Tagli sulla voce, "ehm" e vuoti sono avvisi e non lo fermano: tocca a te riascoltarli e sistemarli. Poi renderizza in piccolo, mette gli effetti, verifica, e alla fine elenca i sottotitoli e le immagini da aprire. Guardale: crop, leggibilità, tagli. Correggi tutto insieme in `edit_plan.json` e rilancia.
6. **Video finale:** quando la bozza va bene, `Programma/monta.py <nome> --finale`: stessi passaggi a piena risoluzione, una volta sola. Se poi l'utente chiede una modifica, di nuovo bozza e poi finale.
7. **Giudizio dell'utente:** ogni volta che c'è un video da guardare, bozza, assaggio o finale, dagli il percorso completo e i minuti dei punti di cui non sei sicuro. Lui risponde in chat con i minuti ("a 0:45 uno zoom"): trova la clip e il secondo nella sorgente prima di toccare il piano. Se vuole cambiare molti tagli, di nuovo `capcut.py --manda`: gli effetti già messi seguono il loro pezzo. Se lo stile vieta un effetto che chiede, chiedi se vale solo per questo video.
8. **Consegna:** progetto modificabile per CapCut con `Programma/timeline.py <nome> --to <cartella>` (sempre per i reel con webcam e sottotitoli; non gestisce titoli e frasi al centro). Altrimenti, a montaggio approvato, `Programma/render.py <nome> --segments` per il kit CapCut completo. Di' cosa hai verificato e cosa resta da giudicare a occhio (ritmo, comicità).

## Regole
- Risoluzione: l'utente vuole tutto almeno in 2K (2560x1440, verticali 1440x2560): ci pensa `output.min_short_side` in `stile.json`. Nei montage `match_source` sale ancora se le clip sono più grandi (4K). Controllala nella riga "Piano valido" di `render.py --check`. I pixel di stile e overlay restano riferiti a `width` x `height` di `stile.json`: li riscala il render.
- Le decisioni creative stanno solo in `edit_plan.json`; aspetto e layout in `stile.json`; pixel della registrazione in `inquadrature/`. Mai nel codice.
- Solo percorsi relativi alla root, con `/`. `Stili Video` contiene uno spazio: nei comandi metti i percorsi tra virgolette.
- Non modificare mai i file sorgente né i progetti di CapCut.
- SFX e overlay si ancorano a `segment_id` + `offset_s` oppure a `source` + `source_time`. Se il punto è stato tagliato il render si ferma: sposta o togli l'effetto.
- Scegli SFX e overlay leggendo `Programma/libreria/manifest.json` (`when_to_use`, `tags`). Un file nuovo va aggiunto al manifest.
- `subtitles.word_edits` usa `"<sorgente>:<i>"`, con `i` da `transcript.json`; stringa vuota nasconde la parola.
