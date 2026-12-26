# Prima configurazione (istruzioni per l'assistente)

Si fa una volta sola, quando manca `config.json` o non c'è nessuno stile, o se l'utente chiede di rifarla. Guida tu: l'utente non deve conoscere terminale o Python. Frasi brevi, esegui tu i comandi. Se si interrompe, leggi `configurazione in corso.txt` in questa cartella (se c'è) e riparti da ciò che manca, senza rifare le domande già risposte.

Presentati in 2-3 righe: guardi un video di riferimento, ne ricavi uno stile, poi monti le sue clip in quel modo sul suo PC.

## Prima di chiedere
Controlla da solo:
- che il programma non sia in Download, dentro lo zip o in OneDrive: se lo è, chiedi **solo** di spostarlo e di riaprire una chat dalla cartella nuova, poi fermati: le domande si fanno lì;
- quanto spazio c'è sui dischi;
- dove potrebbero essere le clip: guarda in `Video` dell'utente e nelle cartelle solite di OBS, NVIDIA, Segra, Medal e Xbox. Guarda solo nomi, date e dimensioni, senza aprire i file. Se ne trovi, proponi la cartella con i video più recenti.

## Domande obbligatorie
Falle **tutte in un solo messaggio, numerate**, e aspetta: non saltarne nessuna, anche se ha già chiesto un montaggio. Togli solo quelle a cui ha già risposto. Se ne lascia indietro qualcuna, richiedi solo quelle, insieme. Se risponde "boh" o "fai tu", proponi una scelta concreta, spiega perché in una riga e chiedi solo un sì. Fa eccezione il video di riferimento, che deve dare lui.

1. **Da dove prendo le clip?** "In quale cartella si trovano le tue clip o registrazioni?". Se l'hai trovata, proponila con quanti video contiene. Altrimenti spiega che è quella in cui salva OBS, Segra, ShadowPlay, Medal o simili. Controlla che esista e che i video siano davvero sul PC, non solo online.
2. **Le copio io?** "Vuoi che copi io da lì, nella cartella del programma, solo le clip che servono a ogni video? Gli originali restano dove sono." Consiglialo. Se dice no, le metterà lui a mano in `1 - Da montare`.
3. **Cartella di lavoro:** "In quale cartella vuoi lavorare e trovare i video finiti?". Proponi un percorso concreto sul disco con più spazio, per esempio `D:\Video`. Dev'essere diversa da quella delle clip e da quella di questo programma. Sconsiglia OneDrive.
4. **Video di riferimento:** "Mandami un video da usare come stile: il file o il link. Cosa ti piace di più di quel video?". È obbligatorio: senza riferimento non c'è stile e non si monta. Se non ne ha uno, aiutalo a cercarlo chiedendo che video vuole fare e quali canali gli piacciono, ma non inventare uno stile al suo posto. Dev'essere **un video preciso**: se manda il link di un canale, di una playlist o una diretta di ore, chiedi quale video.

**Riepilogo:** prima di installare scrivi in un messaggio da dove prendi le clip, se le copi, dove metti i video finiti e quale riferimento usi. Aggiungi cosa si scarica (vedi sotto) e che il lavoro dell'IA consuma i token del suo piano: di più con molte clip, registrazioni lunghe e tante correzioni. Vai avanti solo dopo il suo sì.

**Appena dice sì**, prima di installare, scrivi le quattro risposte in `configurazione in corso.txt` in questa cartella: l'installazione può chiedere di riaprire l'app e la chat nuova riparte da lì. Cancellalo quando la prova gli piace.

## Installazione
Dopo il sì al riepilogo puoi installare. Di' prima cosa stai per installare e quanto occupa: Python, FFmpeg, librerie (circa 0,4 GB, più 2 se il PC ha una scheda NVIDIA) e, alla prima analisi, il modello per la trascrizione (circa 1,6 GB).
1. Quello che manca tra Python 3.12 (`winget install Python.Python.3.12`) e FFmpeg (`winget install Gyan.FFmpeg`). Se dopo non vengono trovati, fai riaprire l'app e di' di scrivere "continua la configurazione" in una chat nuova.
2. In questa cartella:
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r Programma/requirements.txt
   ```
3. Cartelle: `.venv\Scripts\python.exe Programma/reel.py setup --folder "<cartella di lavoro>" --clips "<cartella delle clip>"`. Senza `--clips` se le mette lui a mano.
   La cartella di lavoro è fuori da questo progetto: se il tuo ambiente limita dove puoi scrivere o l'accesso a internet, chiedi l'autorizzazione e spiega a cosa serve.
4. `Programma/reel.py check` finché dice "Tutto pronto". Le librerie NVIDIA (`Programma/requirements-nvidia.txt`) solo se le chiede lui.

Spiegagli le cartelle con il percorso completo: `1 - Da montare` (solo se mette le clip a mano), `2 - Musica` (canzoni, se ne vuole), `3 - Video pronti` (qui trova i risultati). Le copie delle clip stanno in `Progetti/` dentro questa cartella: a video finito gli chiedi se cancellarle.

## Stile e prova
1. Crea lo stile dal riferimento seguendo `NUOVO_STILE.md`, prova compresa. Qui il confronto sullo stile (punto 3), le "Domande per ogni video" di `AGENTS.md` ancora senza risposta e il riepilogo del progetto stanno **in un solo messaggio**: un solo sì e parti.
2. Chiedi cosa cambiare nella prova e correggi lo stile finché gli piace, poi monta il video intero.
3. Chiudi dicendo come si fa ogni volta: apre una chat nuova su questa cartella, scrive *"monta il video nuovo"* e tu rifai le domande, proponendo le risposte dell'ultima volta.
