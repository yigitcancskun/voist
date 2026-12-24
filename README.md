# voist

<p align="left">
  <a href="https://github.com/yigitcancskun/voist"><img src="https://img.shields.io/badge/GitHub-yigitcancskun%2Fvoist-181717?style=flat-square&logo=github&logoColor=white" alt="GitHub" /></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/PyTorch-EE4C2C?style=flat-square&logo=pytorch&logoColor=white" alt="PyTorch" />
  <img src="https://img.shields.io/badge/WebRTC-333333?style=flat-square&logo=webrtc&logoColor=white" alt="WebRTC" />
  <img src="https://img.shields.io/badge/Next.js-000000?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js" />
  <a href="LICENSE"><img src="https://img.shields.io/github/license/yigitcancskun/voist?style=flat-square" alt="License" /></a>
</p>

Türkçe, gerçek zamanlı bir sesli çağrı merkezi ajanı prototipi (bankacılık senaryosu).

```text
mikrofon -> konuşma algılama (VAD) -> STT -> LLM -> TTS -> hoparlör
                                       |
                                       +-> insana devir kuralları
                                       +-> inceleme kuyruğu -> SFT / DPO veri seti
```

## Neler var

- WebRTC ve WebSocket üzerinden canlı görüşme
- Silero / FireRedVAD ile konuşma algılama, kullanıcı araya girince ajanın susması (barge-in)
- Kart kaybı, hesap blokesi gibi durumlarda insana devir kuralları
- Görüşmeleri insan gözüyle inceleme ekranı
- Onaylanan örnekleri SFT ve DPO formatında dışa aktarma
- Next.js operatör paneli (`/rtc`, `/review`, `/exports`)

## Durum ve sınırlar

- Bu bir prototip. Backend testleri sahte bileşenlerle çalışır.
- **Wiro bağlantısı gerçek API ile henüz denenmedi**; kod Wiro dokümanına göre yazıldı.
  Transkriptin yanıtın hangi alanında döndüğü dokümanda belirtilmiyor.
- Wiro'da STT ve TTS kuyruklu işler olarak çalıştığı için gecikme yüksek olabilir.
  Bu yüzden ara transkript varsayılan olarak kapalı.
- Bilgi tabanı yalnızca birkaç örnek bankacılık cümlesinden oluşuyor. Embedding servisi
  tanımlanmazsa arama basit bir hash vektörüyle yapılır.

## Kurulum

```bash
cp .env.example .env        # WIRO_API_KEY değerini doldur
docker compose up --build
```

Panel `http://localhost:3000`, API `http://localhost:8000` adresinde açılır.

Wiro anahtarı olmadan STT ve TTS devre dışı kalır; dil modeli yerine sabit yanıtlar döner.

## Lokal geliştirme

```bash
docker compose up -d postgres qdrant

cd apps/api
uv sync
uv run uvicorn src.main:app --reload --port 8000
```

```bash
pnpm install
pnpm --filter web dev
```

## Testler

```bash
cd apps/api
uv run pytest
```

Mimari ayrıntılar: [architecture.md](architecture.md)

## Lisans

[MIT](LICENSE)
