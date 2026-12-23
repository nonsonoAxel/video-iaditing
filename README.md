# Video IA.diting

Un assistente IA (Claude Code o T3 Code) che monta i tuoi video sul tuo PC Windows, nello stile di un video di riferimento scelto da te. L'IA decide i tagli, FFmpeg li esegue: niente viene caricato online dal programma.

[![Come funziona, in poco più di un minuto](media/come-funziona.webp)](../../releases/latest/download/come-funziona.mp4)

*Clicca sull'anteprima per scaricare il video con l'audio.*

## Scarica
**[Scarica l'ultima versione](../../releases/latest/download/video-iaditing.zip)**, estrai lo zip e apri `LEGGI QUI.txt`.

In breve: aggiungi la cartella `video-iaditing` come **progetto** nell'assistente, apri una chat nuova lì dentro e scrivi *"facciamo la configurazione iniziale"*. Ti chiede:
1. da quale cartella prendere le clip;
2. se copiarle da lì o se le metti tu a mano;
3. in quale cartella di lavoro lasciarti i video finiti;
4. **un video di riferimento**, da cui ricava lo stile di montaggio.

**Un video = una chat nuova, sempre dentro quel progetto.** Per ogni video apri la chat e scrivi *"monta il video nuovo"*: ti chiede che video è, dove lo pubblichi, quali clip usare e cosa tenere fuori, e crea il progetto dopo il tuo sì. Se è tutto uguale alla volta scorsa basta *"come l'altra volta"*.

## Prima di scaricarlo
**Cosa serve:** un PC Windows, un account Claude che possa usare Claude Code (o T3 Code) e circa 10 GB liberi, più lo spazio per le copie delle clip. Una scheda NVIDIA è consigliata: senza funziona, ma più lentamente.

**Cosa si scarica.** Lo zip pesa 2-3 MB. Il resto lo installa l'IA la prima volta, dopo averti chiesto il permesso:

| Cosa | A cosa serve | Spazio sul disco |
|---|---|---|
| Python 3.12 | fa girare il programma | circa 0,1 GB |
| FFmpeg | taglia e crea i video | alcune centinaia di MB |
| Librerie di Python | trascrizione, analisi, supporto NVIDIA | circa 2,4 GB |
| Modello Whisper | riconosce le parole per tagli e sottotitoli | circa 1,6 GB, alla prima analisi |
| yt-dlp | scarica il video di riferimento | pochi MB, solo se dai un link |

CapCut, Premiere o DaVinci servono solo se vuoi ritoccare il video a mano.

**Quanti token consuma.** Il montaggio lo decide l'IA, quindi usa i limiti del tuo piano Claude, e **un video complesso ne consuma parecchi**: tante clip, registrazioni lunghe, molti effetti e molte correzioni. Il primo stile costa più dei video successivi. Trascrizione e creazione del video girano sul tuo PC e non consumano token. Per spendere meno:
- scegli poche clip, oppure indica tu i momenti belli con i minuti;
- lascia il ragionamento dell'IA su Medium;
- manda le correzioni tutte insieme, e sistema a mano i ritocchi piccoli;
- apri una chat nuova per ogni video.

## Cosa ti lascia
- **Il video finito**, pronto da pubblicare.
- **I file per correggerlo a mano** in CapCut, Premiere o DaVinci Resolve: tagli, voce, musica, sottotitoli ed effetti su tracce separate. Se l'IA sbaglia qualcosa lo sistemi tu, oppure glielo scrivi in chat. Con titoli o frasi al centro trovi i pezzi separati da rimontare, invece del progetto già pronto.

## Cosa sa fare
Tagli, sottotitoli con la parola evidenziata, musica a tempo, rallenty, effetti, formati verticali e orizzontali, facecam.

Non contiene stili pronti: ognuno crea i propri. Restano sul suo PC, come video e impostazioni.

## Aggiornare
Scarica la versione nuova ed estraila sopra la vecchia, sostituendo i file. `Stili Video/`, `Progetti/` e `config.json` non sono nello zip e restano come sono.

## Ritoccare in CapCut 10
1. Nuovo progetto. Nel pannello Dettagli premi **Modifica** e metti gli stessi fps del video.
2. **Importa > Timeline**, scegli il file `.xml` e trascinalo sulla timeline: appare un blocco unico.
3. Tasto destro sul blocco > **Annulla clip composta** (**Undo compound clip**): si apre in tracce separate.

Licenze di icone, bandiere e suoni: `credits` in `Programma/libreria/manifest.json`. Font Montserrat e Nunito: SIL OFL.
