# Taverna · Instal·lació i configuració de Discord

## Tria el paquet

| Ordinador | Fitxer |
| --- | --- |
| Windows 10 o 11 x64 | `Taverna-Windows-x64.exe` |
| Mac amb Apple Silicon (M1 o posterior) | `Taverna-macOS-AppleSilicon.dmg` |
| Mac amb processador Intel | `Taverna-macOS-Intel.dmg` |

A Windows, extreu el ZIP de distribució i obre l’EXE. El primer inici pot trigar mentre es prepara el runtime a la carpeta temporal. Al Mac, munta el DMG i arrossega **Taverna.app** a **Aplicacions**. Quan el sistema ho demani, concedeix a Taverna accés al micròfon. A macOS pots revisar-lo a **Configuració del Sistema → Privadesa i seguretat → Micròfon**. A Windows, activa l’accés al micròfon per a aplicacions d’escriptori.

Els paquets de prova de l’automatització poden generar avisos de SmartScreen o quedar bloquejats per Gatekeeper. La distribució a tercers queda pendent de verificar signatura i, al Mac, notarització. Els sumatoris SHA-256 acompanyen la compilació i serveixen per comprovar el fitxer rebut amb un sumatori obtingut d’una font de confiança. [SmartScreen](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation) · [Apple Developer ID](https://developer.apple.com/developer-id/)

Les compilacions del workflow apunten a macOS 14 o posterior. La versió mínima efectiva i la captura de micròfon s’han de comprovar en un Mac físic de cada arquitectura.

## Connecta Discord una vegada

| Sistema | Dispositiu virtual | Sortida a Discord dins Taverna | Entrada de micròfon dins Discord |
| --- | --- | --- | --- |
| Windows | VB-CABLE | CABLE Input | CABLE Output |
| macOS | BlackHole 2ch | BlackHole 2ch | BlackHole 2ch |

1. Instal·la el cable virtual de la teva plataforma si encara no el tens. Segueix les instruccions del fabricant. [VB-CABLE](https://vb-audio.com/Cable/) · [BlackHole](https://existential.audio/blackhole/)
2. Obre **Àudio** a Taverna i tria el micròfon físic, la sortida de la taula i els auriculars físics. A Windows, selecciona l’entrada WASAPI si n’hi ha una. Si el dispositiu que necessites només surt com a MME o WASAPI falla, prova la seva entrada MME.
3. A **Discord → Configuració d’usuari → Veu i vídeo**, tria l’entrada de la taula i selecciona els auriculars físics com a sortida. Mantén també els auriculars com a sortida habitual del sistema.
4. Tria un personatge, prem **Inicia** i comprova els dos mesuradors. Confirma el resultat amb la [prova de micròfon de Discord](https://support.discord.com/hc/en-us/articles/360020641332-Mic-Testing).

**Escolta en directe** envia la veu processada als auriculars amb volum independent. La pots deixar desactivada mentre jugues. La gravació de prova, de fins a 15 segons, permet comparar la veu original amb la modulada pels auriculars i es conserva en memòria mentre Taverna és oberta. El cable virtual no rep la reproducció d’aquesta prova.

Per tornar a la veu natural, prem **F9**. **F8** recupera els efectes i **F10** silencia o reactiva el micròfon. Pots canviar les dreceres a **Àudio**. Funcionen amb Taverna en primer pla.

## Ajusta el perfil una sola vegada

Els canvis es desen automàticament. La marca al costat del nom indica que un preset original té ajustaments personals. A **Perfils** pots duplicar-lo, restaurar-lo o compartir-lo com a JSON. També pots importar el `perfil.json` de sis valors que desava la primera Taverna. Per afegir el quart personatge, crea un perfil i posa-li el nom i els ajustaments que vulguis.

## Si l’àudio es talla

- Reconnecta els auriculars i espera que Taverna torni a trobar els dispositius. A **Àudio**, prem **Actualitza dispositius** per tornar a carregar la llista.
- Si canvies de micròfon, cable o auriculars amb el motor actiu, selecciona els nous dispositius i prem **Aplica la configuració**.
- Si pugen les incidències d’àudio, augmenta el búfer a 30–40 ms i aplica’l. Si els dos mesuradors funcionen però Discord no rep la veu, torna a comprovar l’entrada virtual i la sensibilitat de veu de Discord.
