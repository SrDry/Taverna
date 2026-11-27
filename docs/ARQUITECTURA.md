# Arquitectura i dependències

El prototip consta d’una finestra Tk, un flux PortAudio dúplex i un processador de dues línies de retard amb interpolació i finestra creuada. Al mateix callback aplica filtre de greus i aguts, saturació, compressor instantani, retard amb feedback i límit a ±0,95. El flux dúplex obliga a obrir entrada i sortida com una sola combinació i provoca l’error `-9993` amb determinades seleccions de controladors. La cua de monitorització original descarta mostres quan s’omple. El perfil del prototip es desa al costat del codi en una llista de sis números.

Taverna 2.0 conserva Tk i PortAudio. Redistribueix Python i les biblioteques amb PyInstaller. L’alternativa d’una aplicació escrita íntegrament en C++ requeriria substituir la interfície i la integració d’àudio. La solució híbrida manté l’estructura coneguda i posa la transposició espectral al codi natiu.

| Component | Fitxer | Implementació |
| --- | --- | --- |
| DSP | `taverna/dsp.py` i `native/stretch.cpp` | Comparació amb el DSP original de 48 kHz. Signalsmith en temps real per a to i envolupant espectral. |
| Àudio | `taverna/audio.py` | Fluxos PortAudio separats per micròfon, cable i auriculars. Format i freqüència validats per flux. |
| Perfils i configuració | `taverna/profiles.py` | Presets de fàbrica, còpies personals, validació JSON, migració de llista 1.x i desament atòmic. |
| Interfície | `taverna/ui.py` i `taverna/strings.py` | Tk/ttk natiu amb català, castellà i anglès. |
| Distribució | `Taverna.spec`, `tools/release.py`, `.github/workflows/build.yml` | EXE autocontingut i dos DMG amb .app. Smoke test i SHA-256. |

## Àudio i latència

El dispositiu d’entrada determina el ritme del DSP. Cada sortida té una cua limitada i interpolació fraccional pròpia. El nivell de cua ajusta lleument la relació de mostreig per compensar la deriva entre rellotges. El pas a freqüències més baixes aplica un filtre abans d’interpolar. La captura pren el primer canal. Cada sortida replica el senyal mono als canals necessaris. La monitorització rep el mateix senyal processat que el cable a través d’un flux separat, amb volum propi. La reproducció de prova substitueix només el senyal dels auriculars.

El mode espectral manté el mateix nombre de mostres i introdueix un retard de processament. Amb el control de formants a zero intenta conservar l’envolupant tímbrica quan es modifica el to. Quan el to i els formants són zero, omet l’etapa espectral. La ressonància ajusta la banda mitjana i no genera una segona veu. Morca carrega el mode original, amb les mateixes constants a 48 kHz. A altres freqüències s’escalen les constants temporals. La porta de soroll i els formants són controls del motor espectral.

El sistema reintenta obrir la ruta activa quan detecta que un flux s’ha aturat. La identificació persistent usa l’API i el nom que proporciona PortAudio. Si dos dispositius tenen el mateix nom i la mateixa API, canvia-ne el nom al sistema per poder distingir-los de manera persistent.

Les dades es desen a `%APPDATA%/Taverna` a Windows i a `~/Library/Application Support/Taverna` a macOS. L’àudio es processa localment, i el navegador només s’obre si es prem l’enllaç de descàrrega del controlador.

## Procedència i llicències

| Dependència | Llicència i distribució |
| --- | --- |
| Signalsmith Stretch | MIT. Revisió [88061fd](https://github.com/Signalsmith-Audio/signalsmith-stretch/tree/88061fd4eda56a2353c5d65c74aa3f4ccf76f9da). SHA-256 de l’arxiu original `4dc468e46f208415ca66567cacfd8fb22b01d321fcdb4c2452278fee2426b09d`. |
| Signalsmith Linear | MIT. [0.6.6](https://github.com/Signalsmith-Audio/linear/tree/0.6.6). SHA-256 de l’arxiu original `e6d6a914189894fd728111b2a3209445ecd065aa9a5c1958f41b64ac3cef8b32`. |
| Python | PSF i avisos de tercers. Text complet dins `docs/licenses`. |
| Tcl/Tk | Llicència permissiva de Tcl/Tk. Textos dins `docs/licenses`. |
| NumPy i SciPy | BSD 3-Clause i avisos de les biblioteques natives incloses a les rodes. |
| sounddevice i PortAudio | MIT. El paquet Windows filtra la variant ASIO de la DLL. |
| CFFI i pycparser | MIT i BSD 3-Clause respectivament. |
| PyInstaller | GPL amb [excepció de distribució](https://pyinstaller.org/en/stable/license.html) per a aplicacions empaquetades. |
| VB-CABLE i BlackHole | VB-CABLE és donationware. BlackHole es publica amb GPL-3.0. L’assistent envia a les fonts oficials i els controladors s’instal·len a part. [VB-Audio](https://vb-audio.com/Cable/) · [BlackHole](https://github.com/ExistentialAudio/BlackHole) |

La compilació adjunta les llicències de les versions de les rodes que ha fet servir, més els textos dels components vendorizats i del runtime. El dossier es desa com a `licenses/` a l’artefacte.

## Signatura de distribució

Windows genera un EXE portable sense certificat de codi. Per distribuir-lo firmat, aplica Authenticode i marca de temps abans de generar el sumatori final. A macOS, la signatura ad hoc que prepara PyInstaller no equival a una signatura de distribució. Cal signar el bundle i els seus binaris amb un certificat Developer ID Application i el runtime reforçat, trametre’l a notarització amb `notarytool` i grapar el tiquet al paquet corresponent abans de recalcular el SHA-256. Revalida permisos de micròfon, `codesign` i Gatekeeper a la compilació signada. [Microsoft](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation) · [Apple](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)
