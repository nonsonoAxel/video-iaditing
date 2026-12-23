# Prima configurazione (istruzioni per l'assistente)

Si fa una volta sola, quando manca `config.json` o non c'è nessuno stile, o se l'utente chiede di rifarla. Guida tu: l'utente non deve conoscere terminale o Python. Frasi brevi, **una domanda per messaggio**, esegui tu i comandi. Se si interrompe, riparti da `reel.py check` e da ciò che manca.

Presentati in 2-3 righe: guardi un video di riferimento, ne ricavi uno stile, poi monti le sue clip in quel modo sul suo PC.

## Domande obbligatorie
Falle tutte, in quest'ordine, e **aspetta ogni risposta**: non scegliere al suo posto e non saltarne nessuna, anche se ha già chiesto un montaggio. Salta solo quelle a cui ha già risposto.

1. **Da dove prendo le clip?** "In quale cartella si trovano le tue clip o registrazioni?". È quella in cui salva OBS, Segra, ShadowPlay, Medal o simili. Controlla che esista e di' quanti video ci vedi.
2. **Le copio io?** "Vuoi che copi io da lì, nella cartella di lavoro, solo le clip che servono a ogni video? Gli originali restano dove sono." Consiglialo. Se dice no, le metterà lui a mano in `1 - Da montare`.
3. **Cartella di lavoro:** "In quale cartella vuoi lavorare e trovare i video finiti?". Proponi un percorso concreto sul disco con più spazio, per esempio `D:\Video`. Dev'essere diversa da quella delle clip e da quella di questo programma. Sconsiglia OneDrive.
4. **Video di riferimento:** "Mandami un video da usare come stile: il file o il link. Cosa ti piace di più di quel video?". È obbligatorio: senza riferimento non c'è stile e non si monta. Se non ne ha uno, aiutalo a cercarlo chiedendo che video vuole fare e quali canali gli piacciono, ma non inventare uno stile al suo posto.

## Installazione
Dopo le domande 1-3 puoi installare. Prima di' cosa stai per installare e che si scaricano alcuni GB, più circa 1,6 GB per la trascrizione alla prima analisi.
1. Quello che manca tra Python 3.12 (`winget install Python.Python.3.12`) e FFmpeg (`winget install Gyan.FFmpeg`). Poi può servire riaprire l'assistente.
2. In questa cartella:
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r Programma/requirements.txt
   ```
3. Cartelle: `.venv\Scripts\python.exe Programma/reel.py setup --folder "<cartella di lavoro>" --clips "<cartella delle clip>"`. Senza `--clips` se le mette lui a mano.
4. `Programma/reel.py check` finché dice "Tutto pronto".

Spiegagli le cartelle con il percorso completo: `1 - Da montare` (solo se mette le clip a mano), `2 - Musica` (canzoni, se ne vuole), `3 - Video pronti` (qui trova i risultati). Le copie delle clip stanno in `Progetti/` dentro questa cartella: a video finito si possono cancellare.

## Stile e prova
1. Crea lo stile dal riferimento seguendo `NUOVO_STILE.md`.
2. Fai una prova di 15-30 secondi con le sue clip vere e chiedi cosa cambiare. Correggi lo stile finché gli piace.
3. Chiudi dicendo cosa scrivere ogni volta: *"monta il video nuovo"*.
