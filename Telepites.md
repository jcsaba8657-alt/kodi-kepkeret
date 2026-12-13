# Pi képkeret · LibreELEC / Kodi

LibreELEC alatt futó, ingyenes kiegészítő. A Raspberry Pi a helyi hálózaton szolgálja ki a fotókat a régi iPadnek, vágás nélkül, automatikusan váltva. A meglévő felhős képkeret ettől nem változik. Nincs routeres porttovábbítás, SSH nem szükséges.

**Feltétel:** Kodi 19 (Matrix) vagy újabb, Python 3-mal. Raspberry Pi 4: 64 bites és ARMv7 rendszert is kezel a Drive-rész. A ZIP telepítése a konkrét készüléken még nem lett kipróbálva.

## 1. Telepítés és próba

1. A `service.lutyo.kepkeret-0.1.0.zip` fájlt ne bontsd ki. Másold USB-re, vagy a LibreELEC már beállított saját hálózati megosztására.
2. Kodi: **Kiegészítők → Telepítés ZIP-fájlból**. Válaszd ezt a fájlt. Ha az Ismeretlen források beállítása miatt a Kodi visszalép, kapcsold be a telepítéshez, és ha már kész, visszakapcsolhatod. Csak az ismert ZIP-et válaszd.
3. A Kodi képernyőjén egy üzenet mutatja a generált PIN-t. Az add-on beállításainál saját 6–16 jegyű PIN-t is megadhatsz; ilyenkor indítsd újra a Kodit vagy tiltsd le, majd engedélyezd újra az add-ont. Az iPaden: **`http://192.168.1.50:8098/`** (ha a Pi címe megváltozott, a saját címét használd). A kapcsolat csak az otthoni, megbízható Wi-Fi-re való: a HTTP nem titkosított. Ne nyisd meg ezt a portot az internetre.
4. Fotópróba: a LibreELEC Pictures megosztásában hozz létre egy **Kepkeret** mappát, és másolj oda egy JPG-t. A teljes elérési út `/storage/pictures/Kepkeret/`. A Pi és az iPad legfeljebb két rövid frissítési ciklus alatt veszi észre a képet.
5. A teljes képernyős ikonhoz az iPad Safarijában a helyi cím végére írd a **`/ikon`** útvonalat (pl. `http://192.168.1.50:8098/ikon`). A letölthető aláíratlan **Apple Web Clip** profil csak eltávolítható ikont hoz létre; sem tanúsítványt, sem felügyeletet nem telepít. Csak akkor telepítsd, ha az előnézetben kizárólag a képkeret weblinkje van. A régi felhős ikont megtarthatod, amíg az újjal nincs sikeres próba.

## 2. Google Drive, meghívottakkal

1. Válassz külön Google-fiókot vagy külön mappát. A mappa maradjon privát; csak a kívánt emberek kapjanak szerkesztési jogot. A mappa linkjéből a `/folders/` utáni azonosítót (a kérdőjel és az utána lévő rész nélkül) írd be az add-on **Google Drive-mappa azonosítója** beállításába.
2. Egy modernebb gépen, ahol a Google-bejelentkezést el tudod végezni, a hivatalos [rclone](https://rclone.org/downloads/) programban futtasd: `rclone config`. Új kapcsolat: **driveframe**; szolgáltatás: **Google Drive**; hozzáférés: **drive.readonly**. A böngészőben a Google-nél engedélyezed. A `rclone config file` megmutatja a fájl útvonalát. A Google-jelszót és a fájlt ne küldd chatben.
3. A helyi **rclone.conf** fájlt másold át **drive-source.conf** néven a LibreELEC `/storage/.kodi/userdata/addon_data/service.lutyo.kepkeret/` mappájába. Ez hozzáférési adat, ne tedd nyilvános mappába. Ha Samba van, csak jelszóval védett hálózati fájlmegosztáson másold, vagy használd az USB-t. A mappa az add-on első indulásakor jön létre. Újraindítás után az add-on a saját, védett munkamásolatát használja a tokenfrissítéshez.
4. A Pi a hivatalos rclone 1.76.1 csomagot tölti le, ha nincs már telepített rclone, és a beépített SHA-256 ellenőrzőösszeg ellenőrzése után használja. A Drive-fotókat egyirányúan tölti le a Pi-re; nem ír és nem töröl a Drive-on. A Drive-on törölt kép helyi példánya megmarad. A hozzáférés a Google-fiókra nézve olvasási jogosultság; a kiegészítő csak a beállított mappát másolja. A legszűkebb megoldás egy erre fenntartott Google-fiók.
5. Új fényképekhez a telefon Drive alkalmazásából tölts fel a megosztott mappába. Alapból percenként ellenőrzi a Pi a mappát. A legbiztosabb formátum a JPG. PNG és további formátumok akkor működnek, ha a Kodi Python-környezetében rendelkezésre áll a Pillow. Videót és HEIC-et ez a csomag nem vetít.

Helyi gépen tesztelve: PIN, jogosulatlan képkérés elutasítása, JPEG, képlista, helyi Web Clip-profil. Nem tesztelt: telepítés az adott Pi-re, valódi Google-fiók csatlakoztatása. A [Kodi szolgáltatás-kiegészítő leírása](https://kodi.wiki/view/Service_add-ons), és a [Drive-olvasási beállítások](https://rclone.org/drive/) részletezik az alapokat.
