# Ordex Launcher (Minecraft Launcher)

PyQt6 tabanlı, Python ile geliştirilmiş masaüstü Minecraft başlatıcı arayüzü ve test altyapısı.

> **Yasal Uyarı (Disclaimer):** Bu proje Mojang AB veya Microsoft tarafından geliştirilmemiştir, desteklenmemektedir ve onlarla hiçbir bağlantısı yoktur. Bu repoda Minecraft'a ait hiçbir oyun dosyası (`jar`, `assets`, `libraries`, `versions`, `natives`, `mods` vb.) barındırılmaz.

## Özellikler

- **PyQt6 Arayüz (`launcher.pyw`):** Sürüm seçimi, çözünürlük ve bellek (RAM) ayarlarıyla oyun başlatma.
- **Java Algılama:** Kurulu Java sürümünü otomatik kontrol eder.
- **Klasör Yönetimi:** `versions`, `assets`, `libraries`, `mods`, `resourcepacks`, `shaderpacks`, `skins` dizinlerini yerel `mc/` klasöründe yönetir.
- **Paketleme (`build_exe.py` / `ordex.spec`):** PyInstaller ile tek dosya `.exe` üretimi.
- **Test Altyapısı (`run_tests.py`, `tests/`):** Etkileşim ve başlatma akışları için birim/entegrasyon testleri.

## Teknolojiler

- Python 3
- PyQt6
- PyInstaller (`build_exe.py`, `ordex.spec`)

## Kurulum ve Çalıştırma

```bash
pip install PyQt6
python launcher.pyw
```

### Testleri Çalıştırma

```bash
python run_tests.py
```

### EXE Oluşturma

```bash
python build_exe.py
```
