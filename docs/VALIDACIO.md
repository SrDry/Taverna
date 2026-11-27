# Proves de Taverna

## Resultats automatitzats

La prova d’arrencada de Linux ha exercitat les quatre pantalles, els tres idiomes i la recuperació d’un perfil després de canviar-lo, tant des del codi com des del paquet de prova. L’entorn Linux aporta PortAudio com a biblioteca del sistema. Els paquets objectiu de Windows i macOS la recullen de les rodes de sounddevice.

Les proves s’executen amb `python -m unittest discover -s tests -v`. A Linux x64 han passat les 11 proves amb les dependències fixades del projecte.

- La prova de Morca desa i llegeix un WAV sintètic amb harmònics, fricatives i pauses. Compara la sortida del DSP de 2.0 amb el mètode del prototip sense modificar, a 48 kHz i amb els sis ajustaments finals. L’error màxim observat és de **2,98 × 10⁻⁸** sobre l’escala completa.
- La transposició conserva exactament el nombre de mostres amb tres ajustaments de to. La prova comprova la freqüència dominant, els pics espectrals secundaris i els nivells mínim i màxim. Les proves de formants, silenci, bypass, mute i limitació utilitzen senyals controlats.
- Una prova simula MME a 44,1 kHz com a micròfon i dues sortides WASAPI a 48 kHz. Una altra aplica una diferència de rellotge d’uns 280 ppm i vigila l’ompliment de la cua durant 3.000 blocs. Aquestes proves no obren dispositius físics.
- Les proves de dades cobreixen el preset de fàbrica, les substitucions personals, la configuració persistent, les dreceres, la migració del JSON antic i la importació i exportació del format actual.

## Mesures de processament

Mesura amb `python tools/benchmark.py --seconds 120` en Linux x64 i Python 3.12. Cada fila correspon a 120 s de senyal sintètic, processats a 48 kHz en blocs de 480 mostres. La columna de retard descriu l’etapa de to, abans del sistema d’àudio i de Discord.

| Perfil | Temps de CPU | Bloc de més durada | Retard o límit del DSP |
| --- | ---: | ---: | ---: |
| Morca | 1,37 s | 2,64 ms | 41,3 ms màxim del retard variable |
| Ruwvin | 2,65 s | 2,66 ms | 67,0 ms |
| Chukrut | 2,63 s | 6,69 ms | 67,0 ms |

El pic de memòria resident del procés de prova de Ruwvin, incloses les biblioteques, va ser de **91,1 MiB** en una execució de 30 s de senyal. La mesura del procés de prova exclou la finestra i els fluxos PortAudio.

Per provar durant dues hores amb el ritme de captura, executa `python tools/benchmark.py --profile ruwvin --seconds 7200 --real-time`. La prova acaba amb error si troba mostres no finites o una mida de bloc incorrecta.

## Matriu pendent amb equips físics

| Prova | Criteri d’acceptació |
| --- | --- |
| Windows 10 i 11 x64 amb VB-CABLE | L’EXE s’obre en un PC sense Python. El micròfon WASAPI compartit i una ruta alternativa amb MME arriben a Discord i auriculars. |
| macOS Apple Silicon i Intel amb BlackHole 2ch | El DMG es munta, el bundle s’obre, apareix la petició de micròfon i Discord rep la veu amb Core Audio. Repetir amb una compilació de distribució signada i notaritzada. |
| Arrencada i funcionament local | Amb el cable virtual ja instal·lat, desconnecta la xarxa. Engega Taverna, grava una prova i reprodueix les dues versions. Comprova l’edició, el desament i l’exportació de perfils. |
| Monitorització i retorn | Amb una altra persona parlant per Discord, comprova que el seu àudio només surt pels auriculars. Reprodueix una prova des de Taverna i comprova que el cable virtual només porta el micròfon en directe. |
| Desconnexió i canvi de dispositiu | Desendolla i torna a endollar els auriculars USB. Comprova la reconnexió a la ruta desada. Selecciona un altre dispositiu, aplica’l i comprova el resultat en directe. |
| Qualitat vocal | Grava la mateixa frase en el prototip i en el mode original de 2.0 amb el mateix micròfon. Demana al grup que escolti els perfils espectrals amb la seva veu i valori intel·ligibilitat, sibilants i artefactes als extrems. |
| Prova continuada | Mantén una trucada de dues hores. Registra CPU, memòria, increments de les incidències d’àudio i si el so deriva, es talla o acaba en silenci. Prova les dreceres i canvia de perfil durant la trucada. |
| Latència de punta a punta | Registra simultàniament l’entrada seca i el retorn del cable en dos canals d’una gravació. Mesura la diferència de temps en diversos impulsos i anota API, freqüència i búfer. Si mesures Discord amb un altre ordinador, registra també les condicions de xarxa. |

Els workflows de Windows i macOS encara s’han d’executar. Les xifres del motor no inclouen la latència del micròfon, el dispositiu virtual, els búfers d’àudio o la trucada de Discord.
