<p align="center"><img src="assets/readme/cagri.gif" width="840" alt="Gün batımında İstanbul'da biri telefonda &quot;Kartımı kaybettim, ne yapmalıyım?&quot; diyor. Ses telefon hattından geçip kulaklık takmış bir bilgisayara ulaşıyor. Bilgisayar &quot;Talebinizi aldım. Hemen kontrol ediyorum.&quot; diye yanıtlıyor."></p>

# Voist

**Voist, Türkçe konuşan bir bankacılık çağrı merkezi ajanı prototipidir.** Müşteriyi dinler, sesle cevap verir, riskli bir şey duyduğunda cevap vermeyi bırakıp konuşmayı insana devredilecek diye işaretler ve kararlarını bir insanın inceleyip eğitim verisine çevirebileceği bir kayda dönüştürür. Cevabı dil modeli yazar; "bu konuşma insana gitmeli mi?" sorusuna ise okunabilir kurallar karar verir.

> **Müşteri:** Kartımı kaybettim, ne yapmalıyım?
>
> **Ajan:** Talebinizi aldım. Hemen kontrol ediyorum.
>
> **Müşteri:** SMS kodumu söyleyeyim mi?
>
> **Ajan:** Tamam, sizi canlı temsilciye aktarıyorum. Lütfen hatta kalın.

Bu konuşma **temsilîdir**, gerçek bir çağrıdan alınmadı. Ajanın ilk cevabı, Wiro anahtarı olmadığında (ya da model hata verdiğinde) dönen sabit yanıttır; model bağlıyken cevap farklı olur. İki karar ise koddaki kuralların bu cümlelere verdiği sonuçtur. Görüşme bir telefon hattından değil, tarayıcının mikrofonundan yapılır. Dil modeli, konuşma tanıma ve ses üretimi için kullanılan [Wiro](https://wiro.ai/) bağlantısı gerçek API ile **henüz denenmedi**.

## 1. Dinliyor

<p align="center"><img src="assets/readme/dinle.gif" width="840" alt="Ses dalgası soldan sağa akıyor. Konuşma turuncu, sessizlik gri. 1,1 saniyelik sessizlikten sonra konuşma kesilip yazıya dönüşüyor."></p>

Operatör panelinde mikrofon açılınca ses WebRTC ile sunucuya akar. Müşterinin cümlesinin bittiğine sunucu kendi karar verir: Silero VAD her 32 ms'lik çerçeveyi puanlar, arka arkaya iki çerçeve konuşma derse söz başlar, yaklaşık 1,1 saniyelik sessizlik sözü kapatır. Başlama eşiği (0,52) bitiş eşiğinden (0,35) yüksektir, böylece cümle ortasındaki kısık bir hece konuşmayı bölmez.

Kapanan parçanın ses enerjisi çok düşükse Wiro'ya hiç gönderilmez; her gönderim ayrı bir ücretli iştir. Geçen parça Whisper'ın Türkçe modeline gider; müşterinin sesi diske, metni veritabanına yazılır.

<details>
<summary><strong>Ayrıntılar: sesin yolu ve küçük kararlar</strong></summary>

- WebRTC'den gelen ses 16 kHz, tek kanallı PCM'e çevrilir. WebSocket `audio.chunk` olayıyla base64 ses de kabul eder; panel bunu kullanmaz.
- Konuşmanın hemen öncesindeki yaklaşık 220 ms parçaya eklenir, böylece ilk hece kesilmez. Tek bir söz en fazla 12 saniyedir.
- Silero yüklenemezse basit bir ses enerjisi ölçümü devreye girer.
- Aynı transkript 8 saniye içinde ikinci kez gelirse yok sayılır.
- Ara transkript (`STT_PARTIAL_ENABLED`) varsayılan olarak kapalıdır, çünkü her biri ayrı bir ücretli iştir.

Kod: [`rtc.py`](apps/api/src/services/rtc.py) · [`speech_segmenter.py`](apps/api/src/services/speech_segmenter.py) · [`live_session.py`](apps/api/src/services/live_session.py) · [`stt.py`](apps/api/src/services/stt.py) · [`wiro.py`](apps/api/src/services/wiro.py)

</details>

## 2. Karar veriyor

<p align="center"><img src="assets/readme/karar.gif" width="840" alt="Cümleler bir rayda ilerleyip politika, kalite ve belirsizlik lambalarının altından geçiyor. Kart kaybı cümlesi ajana gidiyor. SMS kodu cümlesinde politika lambası kırmızı yanıyor ve makas insana dönüyor."></p>

Metin dil modeline gitmeden önce üç riskten geçer: politika, kalite ve belirsizlik. Biri `high` olursa model **hiç çağrılmaz**. "Kartımı kaybettim, ne yapmalıyım?" cümlesi kalite kuralından yalnızca 1 puan alır ve ajana gider. "SMS kodumu söyleyeyim mi?" cümlesi ise gizli bilgi kuralından (`policy.secret_or_auth`) 4 puan alır ve politika riski yanar.

Devirde ajan sabit devir cümlesini okur, görüşme `HANDOFF_TRIGGERED` olarak işaretlenir ve gerekçesiyle inceleme kuyruğuna yazılır. Bu bir hat aktarımı değildir: görüşmeyi gerçek bir temsilciye bağlayan bir şey henüz yoktur.

<details>
<summary><strong>Devir kuralları: eşikler, örnekler ve puanların tamamı</strong></summary>

Metin küçük harfe çevrilip Türkçe karakterlerden arındırılır, sonra puanlanır.

| Risk | Neye bakar | Yüksek eşiği |
| --- | --- | --- |
| Politika | Temsilci isteği, PIN/CVV/OTP ve bazı şifre ifadeleri, kart numarası, IBAN, TC kimlik, isteğe bağlı küfür ve hakaret modeli | 4 puan |
| Kalite | Kuruma özel bilgi isteyen sorular, hesap veya paraya dokunan vakalar | 3 puan |
| Belirsizlik | Muğlak ifade, çok kısa cümle, konu tanınamaması, "acil" veya "hemen" | 3 puan |

| Müşteri şunu derse (yazıya döküldüğü haliyle) | Sonuç | Neden |
| --- | --- | --- |
| "Beni temsilciye bağlayın." | Devir | Açık temsilci isteği |
| "Kartımın CVV numarası 123." | Devir | Kart gizli bilgisi |
| "Bir şey oldu." | Devir | Muğlak, kısa ve konusu belirsiz |
| "Merhaba." | Cevap | Belirsizlik `medium`, eşiğin altında |
| "Hesabım bloke oldu." | Cevap | Kalite riski `low` |

| Kural | Puan | Örnek tetikleyiciler |
| --- | --- | --- |
| `escalation.customer_requested` | Politika +5 | "temsilciye bağla", "beni aktar", "insanla konuşmak istiyorum" |
| `policy.secret_or_auth` | Politika +4 | "pin", "cvv", "güvenlik kodu", "otp", "sms kodu"; "şifrem" yalnızca ardından boşluk gelirse ("şifremi" eşleşmez) |
| `policy.sensitive_data` | Politika +3 | "kart numaram", "ibanım", "tc kimlik", "hesap numaram" |
| `toxicity.high` | Politika +4 | Yalnızca `TOXICITY_ENABLED=true` iken, skor 0,85 ve üstü |
| `quality.policy_specific_guidance` | Kalite +2 | "ne kadar sürer", "neden reddedildi", "hangi belgeler" |
| `quality.banking_operational_case` | Kalite +1 | "kartımı kaybettim", "hesabım bloke", "limit artışı" |
| `quality.high_impact_workflow` | Kalite +2 | Kayıp kart ya da hesap blokesi konusunda "maaşım", "etkilenir", "yeniden aç" |
| `uncertainty.ambiguous_request` | Belirsizlik +2 | "bir şey oldu", "sorun var", "çözemedim" |
| `uncertainty.short_request` | Belirsizlik +1 | Üç kelime veya daha kısa |
| `uncertainty.topic_unknown` | Belirsizlik +1 | Konu aşağıdaki beş konudan biri değil |
| `uncertainty.urgency_signal` | Belirsizlik +1 | "acil", "hemen" |

Üç riskte de 2 puan `medium` sayılır. Kart numarası, IBAN veya TC kimlik tek başına 3 puandır ve devir için yetmez; bu cümle dil modeline gider.

Tanınan konular: `lost_card`, `loan_application`, `account_block`, `limit_increase`, `password_operations`, bunların dışında `general`. Şifre işlemleri konusunda politika riski `medium` çıkarsa `high` sayılır.

Kurallar kelime eşleştirmeye dayanır. Okunması ve test edilmesi kolaydır, ama eş anlamlıları, olumsuzlukları ve bağlamı anlamaz.

Kod: [`handoff.py`](apps/api/src/services/handoff.py) · [`session_orchestrator.py`](apps/api/src/services/session_orchestrator.py)

</details>

## 3. Cevap veriyor

<p align="center"><img src="assets/readme/cevap.gif" width="840" alt="Kulaklıklı bilgisayar raftaki notlara bakıyor, yanıtı yazıyor ve hoparlörden söylüyor."></p>

Ajan önce örnek bankacılık notlarını bağlam olarak toplar; bu adımın bütçesi 0,45 saniyedir ve yetişemezse müşteri bekletilmez. Modelden kısa, sakin ve en fazla iki cümlelik bir cevap istenir; token'lar geldikçe panele akar. Cevabın tamamı hazır olunca seslendirilir ve diske kaydedilir.

Seslendirmeden önce metin sese uygun hale getirilir ("yazın" yerine "söyleyin", Markdown işaretleri yok) ve **ajanın kendi cevabı da devir kurallarından geçer**. Model kendi kendine "sizi temsilciye aktarayım" derse o cevap okunmaz, sistemin devir akışı çalışır.

<details>
<summary><strong>Ayrıntılar: bağlam, model ve oynatma</strong></summary>

- Bağlam en fazla 4 cümledir: önce Qdrant sonuçları, yer kalırsa anahtar kelimeye bağlı elle yazılmış ipuçları.
- Cevap 90 çıktı token'ıyla sınırlıdır. Model hata verirse hazır bir yanıt kullanılır.
- Ses 48 kHz istenir. Panel, WebSocket'ten gelen sesi çalar; WebRTC hattındaki kopyayı sessizde tutar. Ses üretimi başarısız olursa tarayıcının Türkçe sesi metni okur.
- Her cevabın bir oynatma kimliği vardır. Yeni bir döngü başlayınca eski token ve sesler geçersiz sayılır.
- Ajan konuşurken gelen ses yazıya dökülmez. Cevap bitince son 220 ms'de konuşma varsa yeni sözün başı yapılır.

Kod: [`retrieval.py`](apps/api/src/services/retrieval.py) · [`llm.py`](apps/api/src/services/llm.py) · [`turkish_text.py`](apps/api/src/services/turkish_text.py) · [`tts.py`](apps/api/src/services/tts.py)

</details>

## 4. İnsan inceliyor

<p align="center"><img src="assets/readme/inceleme.gif" width="840" alt="Masadaki inceleyici bir görüşme kartına onay damgası vuruyor. Onaylanan kart SFT ve DPO disketlerine kaydediliyor."></p>

Canlı görüşmedeki her cevap ve görüşmenin ilk devri, `pending` durumunda bir karar kaydı olur. `/review` ekranında bir insan kaydı onaylar ya da reddeder, **beklenen cevabı** yazar (ajan aslında ne demeliydi?), etiketler ve üç riske 1–3 arası puan verir. Canlı ekranda bir ajan balonuna tıklayarak görüşme sürerken de ayrı bir inceleme kaydı açılabilir; otomatik kayıt yerinde kalır.

`/exports` ekranı yalnızca onaylanan kayıtlardan SFT ve DPO paketleri üretir. Böylece ajanın yanlış cevabı ile insanın düzeltmesi yan yana eğitim verisine dönüşür.

<details>
<summary><strong>SFT ve DPO kayıtlarının biçimi</strong></summary>

`/exports` ekranı yalnızca **onaylanmış** kayıtları paketler ve bir JSON dosyası (kayıt dizisi) olarak indirir. Aşağıdaki örneklerde alan adları koddakiyle aynıdır, içerik temsilîdir.

**SFT:** Beklenen cevap yazılmışsa o, yazılmamışsa ajanın kendi cevabı kullanılır. Sistem komutu konuya göre seçilir ve İngilizcedir.

```json
{
  "messages": [
    { "role": "system", "content": "You are a bank call-center assistant handling lost card requests. ..." },
    { "role": "user", "content": "Kartımı kaybettim, ne yapmalıyım?" },
    { "role": "assistant", "content": "Kartınızı geçici olarak kapatmak için kimliğinizi doğrulayalım. Hazır mısınız?" }
  ],
  "metadata": {
    "case_id": 12,
    "session_id": "…",
    "topic": "lost_card",
    "source": "rtc_live_session",
    "label": ["needs_edit"],
    "reviewer": "ayse",
    "notes": "Önce doğrulama istenmeli.",
    "decision": "respond"
  }
}
```

**DPO:** Yalnızca beklenen cevabı olan kayıtlar alınır. Beklenen cevap `chosen`, ajanın verdiği cevap `rejected` olur.

```json
{
  "prompt": "Kartımı kaybettim, ne yapmalıyım?",
  "chosen": "Kartınızı geçici olarak kapatmak için kimliğinizi doğrulayalım. Hazır mısınız?",
  "rejected": "Talebinizi aldım. Hemen kontrol ediyorum."
}
```

DPO'nun `debug` modunda `prompt` yerine `input` yazılır; ayrıca `system` ve `metadata` alanları eklenir. Sunucu, `chosen` ile `rejected` aynı olan kayıtları elemez; dışa aktarmadan önce ekrandan kontrol edin.

Kod: [`exporter.py`](apps/api/src/services/exporter.py) · [`review-workspace.tsx`](apps/web/components/dashboard/review-workspace.tsx) · [`routes.py`](apps/api/src/api/routes.py) · [`decision.py`](apps/api/src/models/decision.py)

</details>

<p align="center"><img src="assets/readme/kordon.png" width="840" alt=""></p>

## Henüz yapamadıkları

- **Sözünü kesemezsiniz.** Araya girme (barge-in) yoktur; ajan bitirene kadar dinlemez.
- **Önceki cümleyi hatırlamaz.** Modele ve devir kurallarına yalnızca müşterinin son sözü gider.
- **Temsilciye gerçekten bağlamaz.** Cümle okunur ve durum kaydedilir; telefon ya da çağrı merkezi entegrasyonu yoktur.
- **Bankacılık işlemi yapamaz.** Kart kapatamaz, hesap göremez; hazır yanıtlardaki "işlemi başlatıyorum" gibi sözlerin arkasında gerçek bir işlem yoktur.
- **Kimlik doğrulaması yoktur.** Yetkilendirme de yoktur; herkese açık bir sunucuya koymayın.
- **Kişisel veriyi korumaz.** Ses diske, metin PostgreSQL ve Qdrant'a maskelenmeden yazılır, ikisi de Wiro'ya gönderilir. Saklama süresi ve silme özelliği yoktur; gerçek müşteri verisiyle kullanmayın.
- **Kuralları kelime eşleştirir.** "pin" kalıbı "yapınca" içinde de geçtiği için "Ödeme yapınca hata alıyorum" gereksiz yere devredilir; "Temsilciye bağlanmak istemiyorum" da devir sayılır.
- **Ölçülmedi, Wiro ile denenmedi.** Gecikme ve doğruluk ölçülmedi; kod Wiro dokümanına göre yazıldı ve gerçek API ile henüz çalıştırılmadı.

<details>
<summary><strong>Bilinen pürüzler</strong></summary>

- **Docker içinde sesli görüşme denenmedi.** Compose, API için yalnızca TCP 8000 portunu yayınlıyor, WebRTC sesi ise UDP kullanıyor.
- **Devirden sonrası yarım.** Görüşmeyi panel kapatır; sunucu aynı oturuma gelen yeni metne cevap vermeyi sürdürür. İkinci bir devir cevapsız ve karar kaydı oluşturmadan geçer.
- **Canlı olaylar herkese gider.** Bağlı tüm WebSocket istemcileri bütün görüşmelerin olaylarını alır.
- **Gecikme yüksek olabilir.** STT ve TTS'te işin bitmesi, seslendirme için de cevabın tamamı beklenir.
- **Transkriptin yeri belirsiz.** Yanıtın hangi alanında döndüğü Wiro dokümanında belirtilmiyor.
- **Testler uçtan uca değildir.** Dış servisler yerine sahte bileşenlerle çalışır.
- **Bilgisi küçüktür.** Dört örnek not vardır ve sınır da dört olduğu için Qdrant çalışırken her soruda dördü birden modele gider; arama şimdilik seçim yapmaz. Anahtar kelime ipuçları yalnızca Qdrant sonuç vermezse kullanılır.
- **Hash vektörü anlam yakalamaz.** Embedding servisi tanımlanmazsa arama basit bir hash vektörüyle yapılır.
- **Kısa kalıplar her yerde eşleşir.** "pin", "hepinize" içinde de geçer. Ajanın kendi cevabı da aynı kurallardan geçtiği için içinde "yapın" geçen bir cevap devre dönüşür.

</details>

## Sen de ara

Gerekenler: Docker, Node.js 20, [pnpm](https://pnpm.io/) ve bir Wiro API anahtarı.

```bash
cp .env.example .env        # WIRO_API_KEY değerini doldur
pnpm install                # pnpm-lock.yaml depoda yok; web imajı bu dosyayı istiyor
docker compose up --build
```

Panel `http://localhost:3000`, API `http://localhost:8000` adresinde açılır. Postgres ve Qdrant da aynı komutla başlar. İlk derleme PyTorch gibi büyük paketleri indirir. Wiro projeniz "Signature" tipindeyse `WIRO_API_SECRET` değerini de doldurun.

**Anahtar olmadan** konuşma tanıma ve ses üretimi çalışmaz, dil modeli yerine sabit yanıtlar döner. Panelden sesle konuşamazsınız, ama kuralları ve inceleme akışını WebSocket'e metin göndererek deneyebilirsiniz. API ayaktayken `http://localhost:3000` sekmesinin tarayıcı konsolunda:

```js
const ws = new WebSocket("ws://localhost:8000/ws/live-session");
ws.onmessage = (event) => console.log(JSON.parse(event.data));
ws.onopen = () => {
  ws.send(JSON.stringify({ event: "session.start", metadata: { call_id: crypto.randomUUID() } }));
  ws.send(JSON.stringify({ event: "transcript.final", payload: { text: "Beni temsilciye bağlayın." } }));
};
```

Oluşan kayıt `/review` ekranında görünür; sayfa açıksa yenileyin. Başka bir cümle için kodu baştan çalıştırın, her deneme yeni bir görüşme olsun.

<details>
<summary><strong>Ayar tablosu</strong></summary>

Ayarlar ortam değişkenlerinden ya da `.env` dosyasından okunur. Tamamı [`config.py`](apps/api/src/core/config.py) içindedir. Docker Compose ile çalışırken `DATABASE_URL`, `QDRANT_URL`, `WEB_ORIGIN` ve `AUDIO_STORAGE_PATH` değerlerini `docker-compose.yml` belirler; `.env` içindekiler kullanılmaz.

| Değişken | Varsayılan | Açıklama |
| --- | --- | --- |
| `WIRO_API_KEY` | boş | Dil modeli, STT ve TTS için tek anahtar |
| `WIRO_API_SECRET` | boş | Yalnızca "Signature" tipi projeler |
| `WIRO_API_URL` | `https://api.wiro.ai/v1` | STT ve TTS adresi |
| `LLM_BASE_URL` | `https://llm.wiro.ai/v1` | OpenAI uyumlu dil modeli adresi |
| `LLM_MODEL` | `openai/gpt-5-4-mini` | Dil modeli |
| `WIRO_STT_MODEL` | `openai/whisper-large-v3-turbo-turkish` | Konuşma tanıma modeli |
| `WIRO_TTS_MODEL` | `canberkkkkkk/ema-lightning` | Ses üretimi modeli |
| `WIRO_TIMEOUT_SECONDS` | `60` | STT ve TTS zaman aşımı |
| `STT_PARTIAL_ENABLED` | `false` | Konuşma sürerken ara transkript |
| `AGENT_PROFILE` | `turkish_banking` | Sistem komutu; başka bir değer genel çağrı merkezi komutunu seçer |
| `AGENT_BANK_NAME` | `Demo Bank` | Sistem komutunda geçen banka adı |
| `VAD_PROVIDER` | `silero` | `silero`, `heuristic` veya `firered` (aşağıdaki nota bakın) |
| `SILERO_VAD_START_THRESHOLD` | `0.52` | Konuşma başlangıç eşiği |
| `SILERO_VAD_END_THRESHOLD` | `0.35` | Konuşma bitiş eşiği |
| `SILERO_VAD_MIN_SILENCE_MS` | `1100` | Sözü kapatan sessizlik |
| `SILERO_VAD_MAX_UTTERANCE_MS` | `12000` | Tek sözün üst sınırı |
| `TOXICITY_ENABLED` | `false` | Türkçe küfür ve hakaret sınıflandırıcısı (deneysel, bu bağımlılıklarla denenmedi; model hazırlanamazsa sessizce devre dışı kalır) |
| `TOXICITY_TRIGGER_SCORE` | `0.85` | Devri tetikleyen skor |
| `EMBEDDING_API_KEY` | boş | OpenAI uyumlu embedding servisi; boşsa hash vektörü |
| `EMBEDDING_BASE_URL` | `https://api.openai.com/v1` | Embedding adresi |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding modeli |
| `EMBEDDING_DIMENSIONS` | `1536` | Vektör boyutu |
| `RAG_CONTEXT_LIMIT` | `4` | Modele verilen bağlam cümlesi sayısı |
| `DATABASE_URL` | yerel Postgres | `postgresql+asyncpg://…` |
| `QDRANT_URL` / `QDRANT_API_KEY` | `http://localhost:6333` / boş | Vektör veritabanı |
| `AUDIO_STORAGE_PATH` | `data/audio` | Ses kayıtlarının yazıldığı klasör |
| `WEB_ORIGIN` | `http://localhost:3000` | CORS için izinli adres |
| `RTC_ENABLED` | `true` | WebRTC uçları |

`firered` seçeneği için kodda bir bağlayıcı vardır, ama `fireredvad` paketi proje bağımlılıklarında yoktur ve model dosyaları ayrıca gerekir.

</details>

## Envanter

<table>
  <tr>
    <td align="center"><img src="assets/readme/simge-ses.png" width="56" alt=""></td>
    <td><strong>Silero VAD ve Whisper</strong><br>Sözün başını ve sonunu bulur, Türkçe konuşmayı yazıya döker.</td>
  </tr>
  <tr>
    <td align="center"><img src="assets/readme/simge-dil.png" width="56" alt=""></td>
    <td><strong>Dil modeli ve seslendirme</strong><br>Wiro üzerinden <code>gpt-5-4-mini</code> cevabı yazar, <code>ema-lightning</code> seslendirir.</td>
  </tr>
  <tr>
    <td align="center"><img src="assets/readme/simge-bilgi.png" width="56" alt=""></td>
    <td><strong>Qdrant</strong><br>Örnek bankacılık notlarını ve görüşme sözlerini vektör olarak tutar.</td>
  </tr>
  <tr>
    <td align="center"><img src="assets/readme/simge-hat.png" width="56" alt=""></td>
    <td><strong>FastAPI ve WebRTC</strong><br>Sesi sunucuya taşır (aiortc), olayları WebSocket ile geri yollar.</td>
  </tr>
  <tr>
    <td align="center"><img src="assets/readme/simge-panel.png" width="56" alt=""></td>
    <td><strong>Next.js ve React</strong><br>Canlı görüşme, inceleme ve dışa aktarma ekranları.</td>
  </tr>
  <tr>
    <td align="center"><img src="assets/readme/simge-veri.png" width="56" alt=""></td>
    <td><strong>PostgreSQL</strong><br>Görüşmeleri, karar kayıtlarını ve dışa aktarma paketlerini saklar.</td>
  </tr>
</table>

## Geliştirme ve testler

Önce `.env` dosyasını yukarıdaki gibi oluşturun. Node.js 20, Python 3.11 veya üstü ve [uv](https://docs.astral.sh/uv/) gerekir.

```bash
docker compose up -d postgres qdrant

cd apps/api
uv sync
uv run uvicorn src.main:app --reload --port 8000
```

Yerelde çalıştırırken `.env` içindeki `AUDIO_STORAGE_PATH` satırını silin; yoksa ses kayıtları git'in yok saymadığı `apps/api/data/audio` klasörüne yazılır.

Ayrı bir terminalde, depo kökünden:

```bash
pnpm install
pnpm --filter web dev
```

`make api`, `make web` ve `make test` kısayolları da vardır.

```bash
cd apps/api
uv run pytest
```

Testler [`apps/api/tests`](apps/api/tests) altındadır; devir kuralları, ses bölme, orkestrasyon, dışa aktarma, inceleme uçları ve Wiro istemcisi gibi parçaları sınar. Web tarafında otomatik test yoktur. Daha fazla teknik ayrıntı için [architecture.md](architecture.md) var; o belge kaldırılmış araya girme özelliğini hâlâ anlatıyor. Kodla çeliştiği yerde kod geçerlidir.

<details>
<summary><strong>Ekranlar, HTTP ve WebSocket uçları</strong></summary>

| Ekran | Ne işe yarar |
| --- | --- |
| `/rtc` | Canlı görüşme: oturum listesi, mikrofon, sohbet akışı, hızlı inceleme (ana sayfa buraya yönlenir) |
| `/review` | Karar kayıtlarını onaylama, düzeltme, etiketleme |
| `/exports` | SFT ve DPO paketleri oluşturup indirme |

| Yöntem | Yol | İş |
| --- | --- | --- |
| `GET` | `/health` | Sağlık kontrolü |
| `GET` | `/api/sessions` | Son görüşmeler |
| `GET` | `/api/sessions/{id}` | Görüşmenin sözleri, ses kayıtları ve karar kayıtları |
| `GET` / `POST` | `/api/review-cases` | Karar kayıtlarını listeleme ve ekleme |
| `PATCH` | `/api/review-cases/{id}` | Onay, etiket, beklenen cevap, puan |
| `GET` | `/api/export-batches` | Önceki dışa aktarmalar |
| `POST` | `/api/exports/sft` | SFT paketi |
| `POST` | `/api/exports/dpo` | DPO paketi (`train` veya `debug`) |
| `GET` | `/api/audio-assets/{id}` | Kayıtlı ses dosyası |
| `POST` | `/api/rtc/sessions/{id}/offer` | WebRTC teklifi, cevap döner |
| `POST` | `/api/rtc/sessions/{id}/ice-candidate` | ICE adayı (panel kullanmaz, şu an çalışmıyor) |
| `DELETE` | `/api/rtc/sessions/{id}` | Bağlantıyı kapatma |
| `WS` | `/ws/live-session` | Canlı görüşme olayları |

İstemciden gelen WebSocket olayları: `session.start`, `audio.chunk`, `transcript.partial`, `transcript.final`, `playback.started`, `playback.finished`, `session.end`. Şemalar [`schemas/session.py`](apps/api/src/schemas/session.py) içindedir.

</details>

<details>
<summary><strong>Klasör yapısı</strong></summary>

```text
apps/
  api/                 FastAPI arka ucu
    src/
      api/             HTTP uçları ve WebSocket
      core/            ayarlar, servislerin birbirine bağlanması
      db/  models/     veritabanı oturumu ve tablolar
      schemas/         istek, cevap ve olay şemaları
      services/        ses bölme, STT, LLM, TTS, devir, oturum, dışa aktarma, arama
    tests/
  web/                 Next.js operatör paneli
    app/               /rtc, /review, /exports
    components/  lib/
docker-compose.yml     Postgres, Qdrant, API, web
.env.example           örnek ayarlar
Makefile               kısayollar
```

</details>

<p align="center"><img src="assets/readme/kordon.png" width="840" alt=""></p>

## Lisans

[MIT](LICENSE)

<p align="center"><img src="assets/readme/kapanis.png" width="840" alt="Ahize yerine konmuş, görüşme bitmiş."></p>
