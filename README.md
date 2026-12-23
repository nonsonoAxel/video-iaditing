# Video IA.diting

Un assistente IA (Claude Code, Codex o T3 Code) che monta i tuoi video sul tuo PC Windows, nello stile di un video scelto da te.

[![Come funziona, in poco più di un minuto](media/come-funziona.webp)](media/come-funziona.mp4)

*Clicca sull'anteprima per il video con l'audio.*

## Come funziona
1. **[Scarica l'ultima versione](../../releases/latest/download/video-iaditing.zip)**, estrai lo zip e segui `LEGGI QUI.txt`.
2. Apri la cartella `video-iaditing` come **progetto** nell'assistente e scrivi *"facciamo la configurazione iniziale"*. Ti chiede dove sono le clip, dove lasciarti i video e **un video di riferimento** per lo stile. Installa lei quello che manca, dopo il tuo sì.
3. **Un video = una chat nuova, sempre dentro quel progetto.** Scrivi *"monta il video nuovo"* e rispondi alle domande.

Ricevi il **video finito** e i **file per correggerlo a mano** in CapCut, Premiere o DaVinci. Oppure scrivi in chat cosa cambiare.

I tuoi originali non vengono modificati e il programma non carica niente online. L'IA però vede i fotogrammi e le trascrizioni che le servono.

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
Gli stili non sono inclusi: ognuno crea i propri, e restano sul suo PC.

## Quanto pesa
Un PC Windows e circa 10 GB liberi, più le copie delle clip. Con una scheda NVIDIA va più veloce, ma non è obbligatoria.

| Cosa | Spazio |
|---|---|
| Lo zip | 2-3 MB |
| Python e FFmpeg | meno di 1 GB |
| Librerie | circa 2,4 GB |
| Whisper, che trascrive il parlato | circa 1,6 GB |

## Quanti token consuma
Le scelte le fa l'IA con i limiti del tuo piano. Trascrizione e creazione del video girano sul PC e non consumano token.

| Lavoro | Nuovi | Dalla cache | Scritti |
|---|---|---|---|
| Reel verticale di 1 minuto | 130-270 mila | 2-4 milioni | 20-40 mila |
| Highlight di 12 clip, stile nuovo | 420 mila | 7 milioni | 70 mila |
| Un giro di correzioni | 35-90 mila | 1-2,4 milioni | 15-40 mila |

Quelli dalla cache pesano molto meno. Per spendere meno: poche clip, ragionamento su Medium, correzioni tutte insieme.

## Quale modello usare
**Opus se conta il risultato, Gemini Helium per una buona prima versione.** Stesso reel verticale, ragionamento Medium, votato senza sapere chi l'avesse fatto:

| Modello | Tempo | Giudizio |
|---|---|---|
| Claude Opus | non misurato | il migliore: tagli, ironia e tempi |
| Gemini Helium | 9 minuti | molto buono |
| Gemini Neon | 17 minuti | discreto, ma taglia quasi tutto un momento importante |
| Claude Sonnet 5.6 | 10 minuti | tagli e zoom poco sensati |

È una prova sola, e Opus aveva già ricevuto delle correzioni: gli altri no. Con i modelli leggeri, come GPT Luna, il montaggio esce basilare.

## Aggiornare
Estrai la versione nuova sopra la vecchia, sostituendo i file. Stili, progetti e impostazioni restano come sono.

Licenze di icone, bandiere e suoni: `credits` in `Programma/libreria/manifest.json`. Font Montserrat e Nunito: SIL OFL.
