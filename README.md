# Yörünge

Windows için Türkçe çoklu yapay zekâ paneli. Python 3.12 ile çalışır. Ek paket gerektirmez.

## Başlatma

[ZIP paketini indir](https://github.com/turuncumoon/AI-/archive/refs/heads/main.zip).
ZIP dosyasını kendi klasörüne çıkar, Baslat.cmd dosyasına çift tıkla.
Panel http://127.0.0.1:58371 adresinde açılır. Port doluysa tarayıcı başka bir yerel adreste açılır. Sohbet geçmişi porta bağlıdır. Aynı anda tek örnek çalıştır. Durdurmak için Paneli kapat düğmesini kullan.

## Bağlantılar

Bağlantılar > OpenRouter > Anahtar al. Oluşturduğun anahtarı paneldeki alana yapıştır ve Kaydet.
openrouter/free uygun ücretsiz modeli otomatik seçer. Sabit bir ücretsiz model için tam :free kimliğini gir.
İkinci ücretsiz seçenek için Ollama kurup ollama pull qwen3:4b komutunu çalıştır.
Yerel modeli Bağlantılar > Ollama bölümünde kaydet. Donanımına uygun başka bir yerel model de seçebilirsin.
Diğer servisler için API hesabı gerekli. Varsayılan model adları örnektir, gerekirse güncelle.
Ücretsiz modu kapatmak tüm kayıtlı bağlantıları kullanılabilir hale getirir. Hesap limitlerini sağlayıcıdan kontrol et.

## Kullanım

Otomatik mod kayıtlı servisleri listedeki sırayla dener. Hata durumunda mesaj ve son 20 mesaj başka bir servise de gidebilir.
Karşılaştır tüm uygun servislere gönderir, sonraki turda son başarılı yanıtı kullanır.
Yaz ve denetle ikinci bir istek yapar. Uygun ikinci servis yoksa aynı modeli kullanır.
Yerel kullanım sayacı hesap genelindeki bakiyeyi göstermez. Kalan istek sayısı varsa son yanıt başlığından gelir.
Geçmiş tarayıcıda şifresiz tutulur. Hassas bilgi paylaşma. Anahtarlar ve sayaçlar kasa.dat içinde Windows hesabına bağlı şifrelenir.
Kasa dosyasını paylaşma. Başka bir klasöre kopyalanan uygulama aynı tarayıcı ve bağlantı noktasında aynı geçmişi görür.

## Test

Windows terminalinde `python test_panel.py` komutu örnek yanıtlarla çalışır. Gerçek API isteği yapmaz.
