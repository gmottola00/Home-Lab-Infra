# Prova: un agente di coding con un modello locale

Dieci modifiche vere di Ultron e Quaerium, affidate a DeepSeek Harness con
Qwen4-35B-A3B sulla RTX 5080. Serve a decidere se vale la pena collegare un
agente locale a Ultron. Questa cartella non fa parte del cluster: ArgoCD non la legge.

## Cosa serve sul fisso

- Docker 28 o successivo e `nvidia-container-toolkit`. Verifica:
  `docker run --rm --gpus all ubuntu nvidia-smi` deve mostrare la 5080.
- Circa 50 GB liberi, Python 3.10 o successivo, git con accesso ai due repo.
- La GPU libera: `sudo systemctl stop ollama` (dopo la prova: `start`). Nel
  frattempo le app che usano i modelli `local/*` non rispondono.

## Come si lancia

```bash
cd coding-trial
./trial.py setup                    # una volta sola, scarica circa 35 GB
./trial.py model up
./trial.py run 09-reranker-prompt   # il più semplice, per vedere se tutto gira
./trial.py run                      # tutti e dieci, massimo 30 minuti l'uno
./trial.py model down
```

`./trial.py report` ristampa la tabella. In `runs/<compito>/` restano
`change.patch` (la modifica), `events.jsonl` (cosa ha fatto l'agente) e
`verify.log` (i test).

Se la VRAM non basta: `TRIAL_MOE_CACHE=3072 ./trial.py model up`. Se ne avanza
almeno 1 GB (`nvidia-smi`), alzarlo da 6144 rende il modello più veloce.
Altre variabili: `TRIAL_MODEL`, `TRIAL_MINUTES`, `LLAMA_IMAGE`, `TRIAL_REPO_BASE`.

## I compiti

| | Compito | Repo | Difficoltà |
|---|---|---|---|
| 01 | Job falliti e poi riusciti non sono più un problema | Ultron | media |
| 02 | Eventi: tenere i più recenti, non la prima pagina | Ultron | media |
| 03 | Notifiche push solo verso servizi noti | Ultron | facile |
| 04 | Ignorare gli eventi di pod che non esistono più | Ultron | facile |
| 05 | Stato della GPU in `/api/models` | Ultron | media |
| 06 | Chiedere prima di passare da un modello locale a Claude | Ultron | media |
| 07 | Strumenti che fanno una domanda all'utente | Quaerium | difficile |
| 08 | **Nuovo:** vietare i commit di Ultron su `main` | Ultron | facile |
| 09 | **Nuovo:** prompt rotto di `LLMReranker` | Quaerium | facile |
| 10 | **Nuovo:** sessioni che si rompono se uno strumento viene interrotto | Quaerium | difficile |

Da 01 a 07 sono modifiche già fatte: l'agente parte dal commit precedente e i
test nascosti sono quelli del commit vero. Da 08 a 10 sono problemi ancora
aperti: se il risultato è buono, la patch può diventare una PR.

## Come si giudica

"ok" vuol dire che passano i test nascosti e tutti gli altri test del progetto.
Non basta: apri ogni patch e chiediti se l'avresti accettata come PR. Con 6 o 7
accettate su 10 conviene collegare l'agente a Ultron, con meno di 4 no.

## Isolamento

L'agente gira in un container senza privilegi, con una copia del repo che ha un
solo commit. Raggiunge solo il modello: niente Internet, LAN, tailnet o PC. Non
ha token, non vede i test nascosti e non fa push. Le dipendenze si installano
prima, con la rete e senza l'agente. La patch si estrae con una copia di git che
l'agente non può toccare e si verifica in un container senza rete.
