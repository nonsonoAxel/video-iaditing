# Video IA.diting

Un assistente IA (Claude Code, Codex o T3 Code) monta i tuoi video sul tuo PC Windows, nello stile di un video scelto da te.

[![Come funziona, in poco più di un minuto](media/come-funziona.webp)](media/come-funziona.mp4)

*Clicca sull'anteprima per il video con l'audio.*

## Come funziona
1. **[Scarica l'ultima versione](../../releases/latest/download/video-iaditing.zip)**, estrai lo zip e segui `LEGGI QUI.txt`.
2. Apri la cartella `video-iaditing` come **progetto** nell'assistente e scrivi *"facciamo la configurazione iniziale"*. Ti chiede anche **un video di riferimento** per lo stile.
3. **Un video = una chat nuova, sempre in quel progetto.** Scrivi *"monta il video nuovo"* e rispondi alle domande.

Ricevi il **video finito** e i **file per correggerlo** in CapCut, Premiere o DaVinci. I tuoi originali non vengono modificati e il programma non carica niente online, ma l'IA vede i fotogrammi e le trascrizioni che le servono.

```text
video-iaditing/     il PROGETTO da aprire
├─ Stili Video/     uno stile per cartella: li crei tu, restano sul tuo PC
├─ Progetti/        un video per cartella, con le copie delle clip
└─ Programma/       script, font, suoni
```

## Quale modello usare
**Claude Opus con ragionamento Medium.** Sonnet va bene per spendere meno, ma il video va riguardato con più attenzione.

| Modello | Tempo | Costo* | Com'è andato |
|---|---|---|---|
| Claude Opus 5.6 | 10-12 min | circa 2,5 $ | tagli, battute e finale migliori |
| Claude Sonnet 5.6 | 8-11 min | circa 1 $ | buono, ma a volte lascia un vuoto o salta un passaggio |
| Gemini Helium | 9-17 min | non calcolato | buona prima versione, più errori dei due sopra |
| Gemini Neon | 17-18 min | non calcolato | discreto e lento |

**Contano molto le regole dello stile.** Con poche indicazioni Sonnet tagliava a caso; con regole precise e controlli automatici fa buoni video. I modelli leggeri, come GPT Luna, danno un montaggio basilare.

*\*Stima ai prezzi API: con un abbonamento usi i limiti del piano. Poche prove, su reel verticali di circa un minuto; i Gemini su una sola registrazione.*

## Spazio e token
- **Spazio:** circa 10 GB liberi, più le copie delle clip. Quasi 5 GB sono programmi e librerie, da scaricare una volta sola. Una scheda NVIDIA velocizza, ma non è obbligatoria.
- **Token:** un reel di un minuto ne usa circa 150 mila nuovi e 3 milioni dalla cache, che pesano molto meno. Un highlight di 12 clip più del doppio. Trascrizione e creazione del video girano sul PC e non ne usano.
- **Per spendere meno:** poche clip e correzioni tutte in un messaggio.

**Aggiornare:** estrai la versione nuova sopra la vecchia, sostituendo i file. Stili, progetti e impostazioni restano.

Licenze di icone, bandiere e suoni: `credits` in `Programma/libreria/manifest.json`. Font Montserrat e Nunito: SIL OFL.
