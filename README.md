<p align="center"><img src="custom_components/energy_notifier/brand/icon@2x.png" alt="Energy Notifier" width="128"></p>

# Energy Notifier

**[English](#english) · [Italiano](#italiano)**

---

## English

Energy Notifier is a custom integration for Home Assistant that sends a phone notification when power usage goes above your thresholds, or when production (power exported to the grid, i.e. a negative value) goes beyond a limit such as −1800 W. It updates that **same notification** with the current value instead of sending a new one every time, so you are never flooded with alerts.

### What it does

- **Notifies on thresholds:** you get a notification **with sound** when average power crosses a threshold (e.g. 3000 W). Crossing a higher threshold (e.g. 4500 W) alerts you again.
- **Updates in place:** while usage stays high, the notification is replaced with the new value, **silently**, but only when the value changes by at least a set amount (default 100 W).
- **Avoids spam:** a minimum interval between updates and a hysteresis stop the notification from flickering when usage hovers around a threshold.
- **Clears itself:** when usage drops below the first threshold (minus the hysteresis), the notification disappears from your phone.
- **High production:** optional production thresholds send a separate notification when the sensor goes below a negative value (e.g. −1800 W, when solar panels export to the grid). It works exactly like the consumption one: sound on new thresholds, silent updates, cleared when production drops.
- **Configurable from the UI or YAML,** with English and Italian translations. Notification texts follow the language set in Home Assistant.

### Example

Thresholds `3000, 4500`, minimum change 100 W, hysteresis 100 W:

| Average power | What happens |
|---|---|
| 3100 W | Notification with sound (above 3000 W) |
| 3150 W | Nothing (changed by less than 100 W) |
| 3250 W | Silent update |
| 4600 W | Notification with sound (above 4500 W) |
| 2950 W | Silent update (still above 3000 − 100) |
| 2850 W | Notification cleared |

With production threshold `1800` on the same sensor:

| Average power | What happens |
|---|---|
| −1850 W | "High production" notification with sound |
| −2000 W | Silent update |
| −1650 W | Notification cleared (below 1800 − 100) |

### Requirements

- Home Assistant 2025.8 or later (tested on 2026.2).
- The Home Assistant **Companion app** on Android or iOS (`notify.mobile_app_…` services).
- A sensor with the **average** power. Any power unit works (W, kW, MW…): values are converted to W automatically, so thresholds are always in W. For production notifications, the sensor must go negative when you export to the grid (e.g. a grid meter sensor). The **Statistics** helper works well for this: Settings → Devices & services → Helpers → Create helper → Statistics, with characteristic *Average step* (`average_step`) and a max age such as 15 minutes.

### Installation

**With HACS:** HACS → ⋮ → Custom repositories → add `https://github.com/giuseppelafortezza/energy_notifier` with type *Integration*. Then search for **Energy Notifier**, download it and restart Home Assistant.

**Manually:**

1. Copy the `custom_components/energy_notifier` folder into your Home Assistant `/config/custom_components/` folder.
2. Restart Home Assistant.

### Setup from the UI

Go to Settings → Devices & services → Add integration → **Energy Notifier**, then fill in the form. To change thresholds or other settings later, open the integration and click **Configure**. Changes apply right away, with no restart needed.

You can add one notifier per sensor, for example one for the whole house and one for a single appliance.

### Setup from YAML

```yaml
energy_notifier:
  - sensor: sensor.average_power_15_min
    notify: notify.mobile_app_my_phone      # or a list of services
    thresholds: "3000, 4500"
    production_thresholds: "1800"           # optional
    delta: 100
    hysteresis: 100
    min_interval: "00:00:30"
```

Use either the UI or YAML for a given sensor, not both, or you will get every notification twice.

### Options

| Option | Default | Description |
|---|---|---|
| `sensor` | — | Average power sensor (W). |
| `notify` | — | One or more notify services. |
| `thresholds` | — | Consumption thresholds in W, comma-separated. |
| `production_thresholds` | — | Production thresholds in W: notifies when the sensor goes below the negative value. `1800` and `-1800` mean the same. |
| `delta` | 100 | Minimum change in W before the notification is updated. |
| `hysteresis` | 100 | An active threshold turns off only below *threshold − hysteresis*. |
| `min_interval` | 30 s | Minimum time between two silent updates. |
| `tag` | `energy_<sensor>` | *(YAML only)* Notification tag. |
| `title` | translated | *(YAML only)* Custom consumption title; can use `{threshold}`, `{value}`, `{time}`. |
| `production_title` | translated | *(YAML only)* Custom production title, same placeholders. |

### Notes

- **Android:** updates use `alert_once`, so they don't ring or vibrate.
- **iOS:** updates are sent with interruption level `passive`.
- **Battery:** notifications travel over the phone's push channel and are only sent while usage is above a threshold and actually changing, so the impact is negligible.
- **Icon:** the integration ships its own icon in `brand/`, shown by Home Assistant 2026.3 or later.
- **Restarts:** the state is not kept across Home Assistant restarts. If usage is high at that moment, you get one new notification with sound.

---

## Italiano

Energy Notifier è un'integrazione personalizzata per Home Assistant che invia una notifica sul telefono quando il consumo supera le soglie che imposti, oppure quando la produzione (potenza immessa in rete, cioè un valore negativo) supera un limite, ad esempio −1800 W. Quando il valore cambia, aggiorna **la stessa notifica** invece di inviarne una nuova ogni volta, così non vieni sommerso di avvisi.

### Cosa fa

- **Avvisa al superamento delle soglie:** ricevi una notifica **con suono** quando il consumo medio supera una soglia (ad esempio 3000 W). Se superi una soglia più alta (ad esempio 4500 W), vieni avvisato di nuovo.
- **Aggiorna la notifica:** finché il consumo resta alto, la notifica viene sostituita con il nuovo valore, **in silenzio**, ma solo quando il valore cambia almeno di una certa quantità (predefinita 100 W).
- **Evita lo spam:** un intervallo minimo tra gli aggiornamenti e un'isteresi impediscono che la notifica vada e venga quando il consumo oscilla intorno a una soglia.
- **Si cancella da sola:** quando il consumo scende sotto la prima soglia (meno l'isteresi), la notifica sparisce dal telefono.
- **Produzione elevata:** le soglie di produzione, facoltative, inviano una notifica separata quando il sensore scende sotto un valore negativo (ad esempio −1800 W, quando i pannelli solari immettono in rete). Funziona come quella di consumo: suono alle nuove soglie, aggiornamenti silenziosi, rimozione quando la produzione cala.
- **Si configura da interfaccia o da YAML,** con traduzioni in italiano e inglese. I testi delle notifiche seguono la lingua impostata in Home Assistant.

### Esempio

Soglie `3000, 4500`, variazione minima 100 W, isteresi 100 W:

| Consumo medio | Cosa succede |
|---|---|
| 3100 W | Notifica con suono (oltre 3000 W) |
| 3150 W | Nulla (variazione inferiore a 100 W) |
| 3250 W | Aggiornamento silenzioso |
| 4600 W | Notifica con suono (oltre 4500 W) |
| 2950 W | Aggiornamento silenzioso (ancora sopra 3000 − 100) |
| 2850 W | Notifica rimossa |

Con soglia di produzione `1800` sullo stesso sensore:

| Consumo medio | Cosa succede |
|---|---|
| −1850 W | Notifica "Produzione elevata" con suono |
| −2000 W | Aggiornamento silenzioso |
| −1650 W | Notifica rimossa (sotto 1800 − 100) |

### Requisiti

- Home Assistant 2025.8 o successivo (provato sulla 2026.2).
- L'**app Companion** di Home Assistant su Android o iOS (servizi `notify.mobile_app_…`).
- Un sensore con il consumo **medio**. Va bene qualsiasi unità di potenza (W, kW, MW…): i valori vengono convertiti in W automaticamente, quindi le soglie sono sempre in W. Per le notifiche di produzione il sensore deve diventare negativo quando immetti in rete (ad esempio il sensore del contatore di scambio). L'aiutante **Statistiche** è adatto allo scopo: Impostazioni → Dispositivi e servizi → Aiutanti → Crea aiutante → Statistiche, con caratteristica *Media a gradini* (`average_step`) e un'età massima, ad esempio 15 minuti.

### Installazione

**Con HACS:** HACS → ⋮ → Repository personalizzati → aggiungi `https://github.com/giuseppelafortezza/energy_notifier` con tipo *Integrazione*. Poi cerca **Energy Notifier**, scaricala e riavvia Home Assistant.

**Manualmente:**

1. Copia la cartella `custom_components/energy_notifier` nella cartella `/config/custom_components/` di Home Assistant.
2. Riavvia Home Assistant.

### Configurazione da interfaccia

Vai in Impostazioni → Dispositivi e servizi → Aggiungi integrazione → **Energy Notifier** e compila il modulo. Per cambiare le soglie o le altre impostazioni in seguito, apri l'integrazione e premi **Configura**. Le modifiche valgono subito, senza riavvio.

Puoi aggiungere un notificatore per ogni sensore, ad esempio uno per tutta la casa e uno per un singolo elettrodomestico.

### Configurazione da YAML

```yaml
energy_notifier:
  - sensor: sensor.consumo_medio_15_min
    notify: notify.mobile_app_mio_telefono  # oppure una lista di servizi
    thresholds: "3000, 4500"
    production_thresholds: "1800"           # facoltativo
    delta: 100
    hysteresis: 100
    min_interval: "00:00:30"
```

Per ogni sensore usa l'interfaccia oppure lo YAML, non entrambi, altrimenti riceverai ogni notifica due volte.

### Opzioni

| Opzione | Predefinito | Descrizione |
|---|---|---|
| `sensor` | — | Sensore del consumo medio (W). |
| `notify` | — | Uno o più servizi di notifica. |
| `thresholds` | — | Soglie di consumo in W, separate da virgola. |
| `production_thresholds` | — | Soglie di produzione in W: notifica quando il sensore scende sotto il valore negativo. `1800` e `-1800` sono equivalenti. |
| `delta` | 100 | Variazione minima in W prima di aggiornare la notifica. |
| `hysteresis` | 100 | Una soglia attiva si spegne solo sotto *soglia − isteresi*. |
| `min_interval` | 30 s | Tempo minimo tra due aggiornamenti silenziosi. |
| `tag` | `energy_<sensore>` | *(solo YAML)* Tag della notifica. |
| `title` | tradotto | *(solo YAML)* Titolo personalizzato per il consumo; può contenere `{threshold}`, `{value}`, `{time}`. |
| `production_title` | tradotto | *(solo YAML)* Titolo personalizzato per la produzione, stessi segnaposto. |

### Note

- **Android:** gli aggiornamenti usano `alert_once`, quindi non suonano né vibrano.
- **iOS:** gli aggiornamenti vengono inviati con livello di interruzione `passive`.
- **Batteria:** le notifiche passano dal canale push del telefono e vengono inviate solo mentre il consumo è sopra soglia e cambia davvero, quindi l'impatto è trascurabile.
- **Icona:** l'integrazione include la propria icona nella cartella `brand/`, visibile da Home Assistant 2026.3 in poi.
- **Riavvii:** lo stato non viene conservato al riavvio di Home Assistant. Se in quel momento il consumo è alto, riceverai una nuova notifica con suono.
