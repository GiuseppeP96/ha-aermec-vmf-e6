# Aermec VMF-E6 per Home Assistant

**Prototipo sperimentale, non collaudato su Home Assistant o su impianto reale.** Non usare per il controllo di impianti in esercizio. Le scritture sono disabilitate per impostazione predefinita.

## Connessione

Il VMF-E6 usa Modbus RTU seriale, 8N2, baud rate configurabile: 2400, 4800, 9600 o 19200. Per Modbus TCP serve un gateway compatibile TCP/RTU; RTU su TCP è una modalità distinta. Configurare anche l'indirizzo del pannello. L'integrazione serializza le proprie richieste e attende almeno 150 ms tra esse. Non utilizzare altri master o client contemporaneamente sulla stessa linea.

## Cosa indicare in fase di configurazione

| Elemento | Campo | Rilevamento automatico | Cosa fare |
|---|---|---|---|
| Unità esterne (1-4) | "Indirizzi unità esterne confermati" | **No**: il manuale non documenta un indicatore di presenza | **Indicarle**: se il campo è vuoto non viene creata nessuna entità per le unità esterne. |
| Fancoil (1-64) | "Indirizzi fancoil confermati" | Parziale: vengono create le unità con bit "attivo" durante la scansione | Opzionale, ma **consigliato indicarli comunque**: un fancoil non attivo in quel momento può non comparire. |
| Zone MZC (1-30) | "Indici zone MZC confermati" | Parziale, come i fancoil | Opzionale, ma consigliato indicarle. |

Gli indirizzi si separano con virgole, ad esempio `1,2,5`. Il campo vuoto è accettato dal form.

**Modifica successiva:** da **Dispositivi e servizi** → integrazione → **Riconfigura** si possono cambiare gli indirizzi senza cancellare e ricreare l'integrazione. Gli indirizzi aggiunti manualmente si possono anche togliere. **Limite noto:** un'unità rilevata automaticamente resta memorizzata e non si può rimuovere dal campo; per eliminarla oggi occorre cancellare e ricreare l'integrazione.

## Rilevamento e limiti

La scansione legge i conteggi di configurazione del pannello e i bit di attività dei fancoil e delle zone MZC. Un bit attivo è considerato un'indicazione positiva, da verificare su impianto, non una prova garantita di presenza fisica. Un bit inattivo **non** indica necessariamente assenza. Gli indirizzi osservati attivi vengono conservati anche dopo la disattivazione; un errore di lettura non elimina le unità. I conteggi non identificano gli indirizzi individuali.

Le unità esterne non hanno un indicatore individuale di presenza documentato nel manuale: occorre indicare manualmente gli indirizzi confermati. Anche fancoil e zone non ancora osservati attivi possono essere aggiunti manualmente. Per le zone MZC l'indice è `(numero MZC - 1) * 6 + numero zona`. Non è possibile garantire che tutte e sole le unità fisicamente collegate siano rilevate. Le unità osservate sono conservate nello storage di Home Assistant e non vengono eliminate automaticamente.

Una risposta ai registri non garantisce la comunicazione con una specifica unità a valle: l'integrazione non può distinguere sempre un dispositivo scollegato da un dato vecchio o predefinito. Verificare sul pannello. I valori negativi sono interpretati come interi a 16 bit con segno e decimi; questa codifica e gli eventuali valori speciali devono essere verificati sull'hardware.

Sono esposti sensori principali, conteggi e abilitazioni. Le espansioni, ACS e REB non sono ancora rappresentati come dispositivi completi. Nomi delle zone e programmi orari non sono implementati.

## Sospensione delle letture e riavvio della scansione

Se 5 cicli di aggiornamento consecutivi falliscono interamente, l'integrazione **sospende il polling** e non interroga più il bus, per non insistere su una linea guasta o occupata da un altro master.

**Conta come ciclo fallito:** errore di trasporto (connessione rifiutata, timeout, nessuna risposta), risposta incompleta, topologia non valida, exception response Modbus durante la scansione, oppure **nessun gruppo di registri leggibile** nello snapshot.
**Non conta:** un'exception response Modbus su uno o più gruppi di registri, finché almeno un gruppo viene letto (i campi non letti risultano non disponibili). Un timeout, invece, fa fallire l'intero ciclo anche se riguarda una sola unità.

- Il sensore diagnostico **Letture sospese** diventa attivo e riporta il numero di fallimenti consecutivi.
- Il pulsante **Riavvia scansione** azzera il contatore, rilegge la topologia e riprende il polling. Resta disponibile anche durante la sospensione.
- **Recupero automatico:** durante la sospensione viene eseguita una sola lettura di prova (un registro) dopo 5, 15, 30 minuti e poi **ogni ora, senza fermarsi**. Se il pannello risponde (anche con un'exception response Modbus) il polling riprende e la topologia viene riletta. Il contatore dei tentativi si azzera quando un aggiornamento completo riesce.
- La topologia viene riletta al primo ciclo e poi ogni 10 cicli; le unità già osservate restano memorizzate.

Il limite di fallimenti (predefinito 5) e la frequenza di rilettura della topologia (predefinita 10 cicli) si modificano da **Configura** nella scheda dell'integrazione. Durante la sospensione compare anche una segnalazione in **Riparazioni**, che sparisce al ripristino. I tempi della sonda automatica (5, 15, 30 minuti, poi ogni ora) restano fissi. Il comportamento è coperto da test offline e da test con Home Assistant reale e client Modbus simulato; non è stato verificato su hardware.

## Installazione tramite HACS (repository personalizzato)

1. In HACS apri il menu **⋮** → **Repository personalizzati**.
2. Inserisci `https://github.com/GiuseppeP96/ha-aermec-vmf-e6` e scegli la categoria **Integrazione**.
3. Scarica **Aermec VMF-E6**, riavvia Home Assistant e aggiungi l'integrazione da **Dispositivi e servizi**.

Il repository contiene `hacs.json`, `manifest.json` completo e `brand/icon.png`, come richiesto dalla documentazione HACS. L'installazione non è stata ancora provata su un'istanza reale: se HACS segnala un errore di validazione, apri una issue. Il pin `pymodbus==3.13.1` coincide con il vincolo del core di Home Assistant. L'icona è generica e non usa marchi Aermec.

## Installazione manuale per sola prova

Copiare `custom_components/aermec_vmf_e6` in `config/custom_components` di un'istanza Home Assistant di test e riavviare. Aggiungere Aermec VMF-E6 da Dispositivi e servizi. Inserire le impostazioni del gateway e lasciare disabilitate le scritture. Confrontare conteggi, indirizzi, temperature e stati con il pannello. La compatibilità effettiva con la versione Home Assistant e il gateway deve ancora essere verificata.

I comandi sperimentali per i fancoil compaiono solo abilitando le scritture e sono disabilitati nel registro entità per impostazione predefinita. Una risposta positiva o una rilettura del pannello non certifica l'effetto fisico. Errori e timeout durante una scrittura possono lasciare l'esito incerto. Non provare i comandi prima della verifica con personale qualificato.

## Test offline

Dalla radice del workspace:

```sh
python3 -m unittest discover -s ha-aermec-vmf-e6/tests -v
```

I test usano un client simulato: non verificano Home Assistant, pymodbus installato, gateway, comunicazione seriale o impianto fisico.

### Test con Home Assistant reale

I test in `tests_ha/` girano contro il core di Home Assistant (installato con `pytest-homeassistant-custom-component`, richiede Python 3.14) con un client Modbus simulato. Coprono setup, scaricamento, sospensione e riavvio del polling, sonda automatica, config flow (inclusa la verifica della connessione) e diagnostics:

```sh
pip install pytest-homeassistant-custom-component pytest-cov pymodbus==3.13.1 pyserial==3.5
python -m pytest -q tests_ha --cov=custom_components/aermec_vmf_e6
```

Copertura misurata dei soli `tests_ha`: VMF-E6 84%, MINIMODBUS10 66% (la logica dei gateway è coperta in più dagli unittest). Restano non coperti, tra l'altro, le entità con scritture abilitate e molte diramazioni d'errore. Non sostituiscono la prova su hardware reale.

## Mirror MQTT per un Home Assistant remoto (opzionale)

Da Opzioni → «Mirror MQTT» l'integrazione può pubblicare le proprie entità su un broker MQTT con TLS e accettare i comandi dal broker. Serve a replicare le entità su un Home Assistant remoto (per esempio in cloud) senza VPN.

- Usa un **client MQTT proprio**, non l'integrazione MQTT di Home Assistant. In locale non occorre configurare MQTT e non si creano entità MQTT duplicate.
- L'Home Assistant remoto deve avere l'integrazione MQTT collegata allo stesso broker, con lo stesso prefisso di discovery (predefinito `homeassistant`). Le entità compaiono da sole.
- Accesso con certificato client (file CA, certificato e chiave sul filesystem dell'host locale); utente e password sono facoltativi. Il form verifica che i file esistano e che il broker risponda.
- L'opzione «Verifica il certificato del broker» è attiva di default. Va disattivata solo se il certificato del broker non è firmato dalla CA o non è emesso per il suo nome host (equivale a `reject_unauthorized: false` di Zigbee2MQTT): la connessione resta cifrata, ma un server che si spaccia per il broker non verrebbe riconosciuto. In caso di errore la causa esatta è scritta nel log.
- Sono replicate le entità abilitate di tipo sensor, binary_sensor, climate, switch, number, select e button. Le entità disabilitate di default vanno prima abilitate in locale.
- **Entità di diagnostica:** non vengono replicate, a meno di attivare «Replica le entità di diagnostica» nelle opzioni MQTT della voce. Disattivando l'opzione, quelle già pubblicate vengono rimosse dal broker alla connessione successiva. Cambiare credenziali, certificati o questa opzione non ricrea le altre entità nel cloud: solo un cambio di broker o di prefisso le sposta.
  Per gli Aermec conviene attivarla: allarmi e guasti sono entità di diagnostica.
- I comandi ricevuti eseguono il servizio Home Assistant sull'entità locale, con gli stessi controlli di un comando dall'interfaccia: se le scritture sono disabilitate nella configurazione, il comando viene rifiutato. Sono accettati solo comandi per entità di questa voce.
- Disponibilità: un topic con last-will segna offline tutte le entità remote se l'integrazione o la rete cade. I comandi non sono retained, quindi un comando inviato mentre l'integrazione è offline non viene eseguito al ritorno.
- Se si sostituisce un bridge Node-RED con questo mirror, va spento il bridge per le stesse entità, altrimenti nel cloud compaiono doppie.
- Disattivando il mirror (o cambiando broker o prefisso, o eliminando la voce) i topic retained vengono cancellati dal broker e le entità spariscono dall'Home Assistant remoto. Se il broker non è raggiungibile in quel momento resta un avviso nel log e i topic restano sul broker.
- Gli identificativi coincidono con quelli del vecchio bridge Node-RED (`unique_id` `ha_bridge_<entity_id>` e `default_entity_id` uguale all'entity_id locale): nel cloud le entità mantengono lo stesso entity_id. I comandi retained vengono ignorati.
- Le modifiche fatte in locale si propagano subito al cloud, anche dopo l'attivazione del mirror: nome dell'entità, nome del dispositivo, disabilitazione o eliminazione (l'entità sparisce dal cloud). Le modifiche fatte mentre il mirror è spento vengono applicate alla riconnessione successiva. Cambiare l'entity_id locale crea invece un'entità nuova nel cloud, perché l'identificativo remoto deriva dall'entity_id (compatibilità con il vecchio bridge Node-RED): la cronologia e le personalizzazioni fatte nel cloud su quella entità vanno perse. Un nome personalizzato nel cloud ha la precedenza su quello inviato dal locale.
- I certificati e la password sono salvati nelle opzioni della voce. Copiarli in backup richiede attenzione.

## Bus condiviso

Più voci di configurazione sulla stessa porta seriale o sullo stesso convertitore TCP condividono un solo client e si alternano richiesta per richiesta, anche con le altre integrazioni Modbus (MINIMODBUS10, temperature collector, relè Waveshare), con la pausa minima tra due richieste che il pannello richiede.
