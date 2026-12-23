# Video IA.diting

Un assistente IA (Claude Code, Codex o T3 Code) che monta i tuoi video sul tuo PC Windows, nello stile di un video di riferimento scelto da te. L'IA decide i tagli, FFmpeg li esegue: il programma non carica niente online. L'IA però vede i fotogrammi e le trascrizioni che le servono, come qualunque cosa le mandi in chat.

[![Come funziona, in poco più di un minuto](media/come-funziona.webp)](media/come-funziona.mp4)

*Clicca sull'anteprima per vedere il video con l'audio.*

## Come funziona
**[Scarica l'ultima versione](../../releases/latest/download/video-iaditing.zip)**, estrai lo zip e apri `LEGGI QUI.txt`.

In breve: aggiungi la cartella `video-iaditing` come **progetto** nell'assistente, apri una chat nuova lì dentro e scrivi *"facciamo la configurazione iniziale"*. Ti chiede:
1. da quale cartella prendere le clip;
2. se copiarle da lì o se le metti tu a mano;
3. in quale cartella di lavoro lasciarti i video finiti;
4. **un video di riferimento**, da cui ricava lo stile di montaggio.

**Un video = una chat nuova, sempre dentro quel progetto.** Per ogni video apri la chat e scrivi *"monta il video nuovo"*: ti chiede che video è, dove lo pubblichi, quali clip usare e cosa tenere fuori, e crea il progetto dopo il tuo sì. Se è tutto uguale alla volta scorsa basta *"come l'altra volta"*.

## Quanto pesa
Servono un PC Windows, un account Claude o ChatGPT che possa usare Claude Code o Codex e circa 10 GB liberi, più lo spazio per le copie delle clip. Una scheda NVIDIA è consigliata: senza funziona, ma più lentamente.

| Cosa | A cosa serve | Spazio sul disco |
|---|---|---|
| Lo zip | il programma | 2-3 MB |
| Python 3.12 | fa girare il programma | circa 0,1 GB |
| FFmpeg | taglia e crea i video | alcune centinaia di MB |
| Librerie di Python | trascrizione, analisi, supporto NVIDIA | circa 2,4 GB |
| Modello Whisper | riconosce le parole per tagli e sottotitoli | circa 1,6 GB, alla prima analisi |
| yt-dlp | scarica il video di riferimento | pochi MB, solo se dai un link |

Lo zip è l'unica cosa che scarichi tu: il resto lo installa l'IA la prima volta, dopo averti chiesto il permesso. CapCut, Premiere o DaVinci servono solo se vuoi ritoccare il video a mano.

## Quanti token consuma
Il montaggio lo decide l'IA, quindi usa i limiti del tuo piano. Trascrizione e creazione del video girano sul PC e non consumano token. Montaggi veri, misurati:

| Lavoro | Letti la prima volta | Riletti dalla cache | Scritti dall'IA |
|---|---|---|---|
| Video verticale semplice, prima versione (Claude) | circa 130 mila | 1,7 milioni | 20 mila |
| Highlight di 12 clip con stile nuovo, prima versione (Claude) | circa 420 mila | 7 milioni | 70 mila |
| Ogni giro di correzioni (Claude) | 35-90 mila | 1-2,4 milioni | 15-40 mila |
| Highlight di 15 secondi da 3 clip, con stile nuovo (Codex con GPT-6 Luna) | circa 65 mila | 1,2 milioni | 9 mila |

**Il modello conta.** Tagli, ritmo ed effetti li sceglie l'IA: usa il modello più capace che hai. Quelli leggeri, come GPT Luna o Claude Haiku, consumano meno ma sono pensati per compiti semplici. Nella nostra prova Luna ha fatto un montaggio corretto ma basilare: tre gol in fila, stacchi netti, niente effetti né sottotitoli.

I token riletti dalla cache pesano molto meno degli altri. Sono ordini di grandezza: cambiano con il modello e con il video. **Un video complesso ne consuma parecchi**: tante clip, registrazioni lunghe, molti effetti, molte correzioni. Per spendere meno:
- scegli poche clip, oppure indica tu i momenti belli con i minuti;
- lascia il ragionamento dell'IA su Medium;
- manda le correzioni tutte insieme, e sistema a mano i ritocchi piccoli;
- apri una chat nuova per ogni video.

## Cosa ti lascia
- **Il video finito**, pronto da pubblicare.
- **I file per correggerlo a mano** in CapCut, Premiere o DaVinci Resolve: tagli, voce, musica, sottotitoli ed effetti su tracce separate. Se l'IA sbaglia qualcosa lo sistemi tu, oppure glielo scrivi in chat. Con titoli o frasi al centro trovi i pezzi separati da rimontare, invece del progetto già pronto.

## Com'è fatta la cartella
```mermaid
flowchart LR
  P["📁 video-iaditing<br/><b>il PROGETTO da aprire</b>"]
  P --> S["🎨 Stili Video<br/>uno stile per cartella"]
  P --> V["🎬 Progetti<br/>un video per cartella"]
  P --> G["⚙️ Programma<br/>script, font, suoni"]
  C["📁 Le tue clip<br/>mai modificate"] -- copia --> V
  V -- consegna --> D["📁 Cartella di lavoro<br/>3 - Video pronti"]
```
```
video-iaditing/              il progetto da aprire nell'assistente
├─ LEGGI QUI.txt             da dove iniziare
├─ AGENTS.md                 istruzioni per l'IA
├─ Stili Video/
│  └─ <stile>/               creato dal tuo video di riferimento
│     ├─ REGOLE.md           come si monta
│     └─ stile.json          aspetto: formato, sottotitoli, colori
├─ Progetti/
│  └─ <video>/               un video, una chat
│     ├─ clip1.mp4 ...       copie delle tue clip
│     ├─ edit_plan.json      le scelte di montaggio dell'IA
│     ├─ finale/             il video finito
│     └─ File di lavoro/     passaggi intermedi, si può cancellare
└─ Programma/                script e libreria di font, icone e suoni

<cartella di lavoro>/        scelta da te, fuori dal programma
├─ 1 - Da montare/           clip messe a mano, se non le copia l'IA
├─ 2 - Musica/               le tue canzoni
└─ 3 - Video pronti/         video finito e file per correggerlo a mano
```

## Cosa sa fare
Tagli, sottotitoli con la parola evidenziata, musica a tempo, rallenty, effetti, formati verticali e orizzontali, facecam.

Non contiene stili pronti: ognuno crea i propri. Restano sul suo PC, come video e impostazioni.

## Se usi Codex
Al primo avvio Windows può chiedere i permessi di amministratore per la sandbox di Codex: è Codex che la prepara, non questo programma. Se Codex chiede di scrivere nella cartella di lavoro o di scaricare qualcosa, autorizzalo: quella cartella sta fuori dal progetto.

## Aggiornare
Scarica la versione nuova ed estraila sopra la vecchia, sostituendo i file. `Stili Video/`, `Progetti/` e `config.json` non sono nello zip e restano come sono.

## Ritoccare in CapCut 10
1. Nuovo progetto. Nel pannello Dettagli premi **Modifica** e metti gli stessi fps del video.
2. **Importa > Timeline**, scegli il file `.xml` e trascinalo sulla timeline: appare un blocco unico.
3. Tasto destro sul blocco > **Annulla clip composta** (**Undo compound clip**): si apre in tracce separate.

Licenze di icone, bandiere e suoni: `credits` in `Programma/libreria/manifest.json`. Font Montserrat e Nunito: SIL OFL.
