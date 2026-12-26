# Creare uno stile da un video di riferimento (istruzioni per l'assistente)

Si copia **il modo di montare**: ritmo, struttura, formato, testi, uso dell'audio. Mai il materiale: niente immagini, musica, voci, loghi o nome del canale di riferimento nei video dell'utente.

## 1. Procurati il video
- **File:** usalo dov'è, senza modificarlo.
- **Link:** `.venv\Scripts\python.exe -m pip install yt-dlp`, poi `.venv\Scripts\python.exe -m yt_dlp -S res:1080 -o "Stili Video/<stile>/riferimento/video.%(ext)s" "<link>"`. Per `<stile>` scegli già tu un nome breve. Serve solo per l'analisi. Se il sito chiede l'accesso o blocca, non aggirarlo: chiedi il file, oppure un altro video simile.

## 2. Studialo
1. `Programma/reference.py "<video>" --parole`: durata, tagli, neri, volume, tempo della musica, parole.
2. `Programma/look.py "<video>"`: griglie di fotogrammi da aprire come immagini. Tutto il video, poi più fitto (`--from --to --every 0.1`) su apertura, primi tagli, momenti forti e finale. **Guardalo davvero**: i numeri non bastano e lampi o esplosioni possono sembrare tagli.
3. Annota: apertura e chiusura; durata delle inquadrature e dove rallenta o accelera; cosa succede prima e dopo ogni momento forte; tagli a tempo o no; formato e disposizione (facecam, gioco, testi); sottotitoli e titoli (posizione, grandezza, colore, quante parole); effetti e quanto spesso; rapporto fra voce, gioco e musica.

Se non puoi sentire l'audio, dillo: genere e atmosfera della musica chiedili all'utente.

## 3. Confronta con l'utente
In un messaggio breve, lo stesso del riepilogo del progetto, così basta un solo sì: cosa hai visto, cosa riprenderai, cosa cambierà con le sue clip. Nello stesso messaggio chiedi, insieme, solo le cose che il video non dice:
- quali parti gli interessano davvero e quali non vuole riprendere;
- che genere di musica preferisce, se è diverso da quello del riferimento;
- voci sue e degli amici: tenerle? con i sottotitoli?

Canzone, clip e cosa tenere fuori cambiano a ogni video: stanno nelle "Domande per ogni video" di `AGENTS.md`, non qui.

## 4. Scrivi lo stile in `Stili Video/<nome stile>/`
- **`REGOLE.md`:** come si monta, in frasi precise e misurate ("una clip ogni 3-6 s, stacco 1-2 s dopo il gol"), non impressioni. Separa **cosa resta sempre** da **cosa cambia a ogni video** (musica, durata, clip, finale): uno stile non è la copia di un solo video. Più le regole sono precise, meno errori fa chi monta, soprattutto con un modello più leggero.
- **`stile.json`:** parti da `Programma/modello_stile.json`. Campi:
  - `output`: disegno di riferimento (`width` x `height`, verticale 1080x1920), `fps`, `min_short_side` (1440 = almeno 2K), `match_source` per salire alla risoluzione delle clip.
  - `layouts`: per ogni disposizione `regions`, cioè quale zona della clip (`region`) finisce in quale rettangolo `dst` [x, y, larghezza, altezza]. `frame` è la clip intera. `subtitle_y`: altezza dei sottotitoli. Facoltativi: `fade_in_s`, `target_lufs`, `blur`, `brightness`, `lowpass_hz`, `audio_fade_out_s`.
  - `subtitles`: font, `size`, colori, `max_words`, `max_chars`, `uppercase`, `strip_punctuation`. `active_color` è la parola pronunciata.
  - `titles` (targhette) e `cards` (frasi al centro) servono solo se lo stile li usa: i campi si leggono in `Programma/titles.py`.
  - `effects.defaults`: aspetto di partenza di ogni effetto. Limiti facoltativi in `effects`, che `verify.py --cuts` controlla da solo: `avoid` (effetti da non usare mai), `max_zooms`, `min_s` (durata minima per tipo), `max_dim_s` (sfocatura massima), `no_text_on` (inquadrature senza scritte), `max_silence_s` (secondi senza parole, solo per video parlati). Se l'utente boccia qualcosa che si può misurare, il limite va qui; in `REGOLE.md` basta nominarlo.
  - `audio`: volume finale; `per_source` pareggia clip registrate a volumi diversi.
- **`inquadrature/<nome>.json`:** solo se la registrazione va ritagliata (facecam, gioco, barre). La crea `Programma/calibrate_crop.py`.

Se il riferimento usa qualcosa che il programma non fa, scrivi un piccolo script nella cartella dello stile. Non modificare `Programma/`: un aggiornamento lo sovrascriverebbe.

## 5. Prova
Se il video dura fino a un minuto, la prova è il video stesso. Se è più lungo, e solo con uno stile nuovo, al posto dell'assaggio monta prima 15-30 secondi con le clip dell'utente, tagli in CapCut compresi, e correggi finché gli piace. Verifica come in `AGENTS.md`, confronta la griglia con quella del riferimento e di' cosa hai ripreso e cosa no. Riporta ogni correzione dell'utente in `REGOLE.md`.
