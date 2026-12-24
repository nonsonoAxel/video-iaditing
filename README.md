# Video IA.diting

Un assistente IA (Claude Code, Codex o T3 Code) monta i tuoi video sul tuo PC Windows, nello stile di un video scelto da te.

[![Come funziona, in poco più di un minuto](media/come-funziona.webp)](media/come-funziona.mp4)

*Clicca per il video con l'audio.*

## Come funziona
1. **[Scarica l'ultima versione](../../releases/latest/download/video-iaditing.zip)**, estrai lo zip e segui `LEGGI QUI.txt`.
2. Apri la cartella `video-iaditing` come **progetto** nell'assistente e scrivi *"facciamo la configurazione iniziale"*.
3. **Un video = una chat nuova in quel progetto.** Scrivi *"monta il video nuovo"* e rispondi alle domande.

Ricevi il **video finito** e i **file per correggerlo** in CapCut, Premiere o DaVinci. Gli originali non vengono modificati. Il programma non carica niente online, ma l'IA vede i fotogrammi e le trascrizioni che le servono.

```text
video-iaditing/     il PROGETTO da aprire
├─ Stili Video/     uno stile per cartella, li crei tu
├─ Progetti/        un video per cartella
└─ Programma/       script, font, suoni
```

## Quale modello usare
**Claude Opus, ragionamento Medium.** Sonnet per spendere meno, riguardando meglio il video.

| Modello | Tempo | Costo* | Risultato |
|---|---|---|---|
| Claude Opus 5.6 | 10-12 min | 2,5 $ | tagli, battute e finale migliori |
| Claude Sonnet 5.6 | 8-11 min | 1 $ | buono, qualche vuoto o passaggio saltato |
| Gemini Helium | 9-17 min | – | buona prima versione, più errori |
| Gemini Neon | 17-18 min | – | discreto e lento |

Più lo stile è preciso, meno conta il modello: con regole vaghe Sonnet tagliava a caso. Quelli leggeri, come GPT Luna, danno un montaggio basilare.

*\*Stima ai prezzi API, con un abbonamento usi i limiti del piano. Poche prove, su reel di circa un minuto.*

## Spazio e token
- **Spazio:** circa 10 GB liberi, più le copie delle clip. Scheda NVIDIA consigliata, non obbligatoria.
- **Token:** un reel di un minuto ne usa circa 150 mila nuovi e 3 milioni dalla cache, che pesano molto meno. Un highlight di 12 clip più del doppio. Risparmi con poche clip e le correzioni in un solo messaggio.

**Aggiornare:** estrai la versione nuova sopra la vecchia. Stili, progetti e impostazioni restano.

Licenze: `credits` in `Programma/libreria/manifest.json`. Font Montserrat e Nunito: SIL OFL.
