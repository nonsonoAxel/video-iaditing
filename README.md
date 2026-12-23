# video-ai-studio

Un assistente IA (Claude Code o T3 Code) che monta i tuoi video sul tuo PC Windows, nello stile di un video di riferimento scelto da te. L'IA decide i tagli, FFmpeg li esegue: niente viene caricato online dal programma.

## Scarica
**[Scarica l'ultima versione](../../releases/latest/download/video-ai-studio.zip)**, estrai lo zip e apri `LEGGI QUI.txt`.

In breve: apri la cartella `video-ai-studio` con l'assistente e scrivi *"facciamo la configurazione iniziale"*. Ti chiede:
1. da quale cartella prendere le clip;
2. se copiarle da lì o se le metti tu a mano;
3. in quale cartella di lavoro lasciarti i video finiti;
4. **un video di riferimento**, da cui ricava lo stile di montaggio.

## Cosa sa fare
Tagli, sottotitoli con la parola evidenziata, musica a tempo, rallenty, effetti, formati verticali e orizzontali, facecam, uscita per CapCut.

Non contiene stili pronti: ognuno crea i propri. Restano sul suo PC, come video e impostazioni.

## Aggiornare
Scarica la versione nuova ed estraila sopra la vecchia, sostituendo i file. `Stili Video/`, `Progetti/` e `config.json` non sono nello zip e restano come sono.

## Ritoccare in CapCut 10
1. Nuovo progetto. Nel pannello Dettagli premi **Modifica** e metti 60 fps.
2. **Importa > Timeline**, scegli il file `.xml` e trascinalo sulla timeline: appare un blocco unico.
3. Tasto destro sul blocco > **Annulla clip composta** (**Undo compound clip**): si apre in tracce separate.

Licenze di icone, bandiere e suoni: `credits` in `Programma/libreria/manifest.json`. Font Montserrat e Nunito: SIL OFL.
