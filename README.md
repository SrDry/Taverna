# Taverna 2.0

Modulador de veu local per a partides de D&D. Una instal·lació per a tot el grup, amb perfils personals i rutes d’àudio pròpies a cada ordinador.

- [Instal·lació i Discord](docs/INSTALLACIO.md)
- [Arquitectura i llicències](docs/ARQUITECTURA.md)
- [Proves automatitzades i validació amb equips físics](docs/VALIDACIO.md)
- [Registre de canvis](CHANGELOG.md)

## Compila els binaris de distribució

1. Extreu aquest projecte i puja el contingut de la carpeta `Taverna` a l’arrel d’un repositori de GitHub. Conserva el directori ocult `.github`.
2. A **Actions → Build Taverna → Run workflow**, selecciona la branca que conté el projecte.
3. A l’execució completada, descarrega els tres artefactes. Cadascun conté el binari, el seu SHA-256, la guia d’instal·lació i els avisos de llicència.
4. Valida la ruta d’àudio amb un ordinador de cada plataforma abans de compartir la compilació.

| Artefacte d’Actions | Fitxer principal | Entorn natiu |
| --- | --- | --- |
| Taverna-Windows-x64 | `Taverna-Windows-x64.exe` | Windows Server 2022 x64 |
| Taverna-macOS-AppleSilicon | `Taverna-macOS-AppleSilicon.dmg` | macOS 15 arm64 |
| Taverna-macOS-Intel | `Taverna-macOS-Intel.dmg` | macOS 15 Intel |

Les compilacions del workflow són candidates de prova. El workflow s’executa també en etiquetes `v*` i els artefactes es poden descarregar des d’Actions. Cada entorn compila l’extensió, executa les proves i comprova l’arrencada del paquet abans de posar-lo a disposició.

## Compila localment en una màquina de desenvolupament

Cal Python 3.12 amb Tcl/Tk, un compilador C++17 i, a macOS, les eines de línia d’ordres d’Xcode. A Windows, utilitza Visual Studio Build Tools amb el component C++. Les persones que rebin el paquet final poden executar-lo sense instal·lar aquestes eines.

```sh
python -m pip install --only-binary=:all: -r requirements-build.txt
python setup.py build_ext --inplace
python -m unittest discover -s tests -v
python Taverna.py
python tools/release.py
```

Els paquets es generen a `release/`. La distribució usa una recepta comuna i versions Python de dependències fixades. La imatge de l’entorn, el compilador i les metadades del sistema poden canviar els bytes entre compilacions. Els sumatoris identifiquen cada binari generat.
