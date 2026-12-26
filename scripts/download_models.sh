#!/usr/bin/env bash
# Downloads every model weight from non-HuggingFace hosts, resumable and checksummed.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
M="$ROOT/models"; T="$ROOT/third_party"
mkdir -p "$M/whisper" "$M/translate" "$M/tts" "$M/voice" "$M/face" "$M/lipsync" "$T"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1

fetch() { # url destination
  if [ -s "$2" ]; then echo "have $(basename "$2")"; return; fi
  echo "get  $1"
  curl -fL --retry 5 --retry-delay 3 -C - -o "$2.part" "$1"
  mv "$2.part" "$2"
}

WHISPER="${LIPSY_WHISPER_MODEL:-large-v3-turbo}"
case "$WHISPER" in
  large-v3-turbo) W=aff26ae408abcba5fbf8813c21e62b0941638c5f6eebfb145be0c9839262a19a ;;
  medium) W=345ae4da62f9b3d59415adc60127b97c714f32e89e936602e85993674d08dcb1 ;;
  small) W=9ecf779972d90ba49c06d968637d720dd632c55bbf19d441fb42bf17a411e794 ;;
  *) echo "unknown whisper model $WHISPER"; exit 1 ;;
esac
fetch "https://openaipublic.azureedge.net/main/whisper/models/$W/$WHISPER.pt" "$M/whisper/$WHISPER.pt"
echo "$W  $M/whisper/$WHISPER.pt" | shasum -a 256 -c -

fetch "https://object.pouta.csc.fi/Tatoeba-MT-models/eng-spa/opusTCv20210807+bt_transformer-big_2022-03-13.zip" "$M/translate/opus-en-es.zip"

# Stock Spanish voice (Piper). Override with LIPSY_SPANISH_VOICE=es_ES-davefx-medium for Spain.
VOICE="vits-piper-${LIPSY_SPANISH_VOICE:-es_MX-claude-high}"
fetch "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/$VOICE.tar.bz2" "$M/tts/$VOICE.tar.bz2"
[ -d "$M/tts/$VOICE" ] || tar -xjf "$M/tts/$VOICE.tar.bz2" -C "$M/tts"

# Voice conversion (kNN-VC): moves the Spanish speech into the speaker's own voice.
KNN=https://github.com/bshall/knn-vc/releases/download/v0.1
fetch "$KNN/WavLM-Large.pt" "$M/voice/WavLM-Large.pt"
fetch "$KNN/prematch_g_02500000.pt" "$M/voice/prematch_g_02500000.pt"
if [ ! -d "$T/knn-vc" ]; then
  git clone --quiet https://github.com/bshall/knn-vc "$T/knn-vc"
  git -C "$T/knn-vc" checkout --quiet c616845c4e309e24d5927f15adbdf277a3d65358
fi

fetch https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx "$M/face/yunet.onnx"
fetch https://github.com/justinjohn0306/Wav2Lip/releases/download/models/wav2lip_gan.pth "$M/lipsync/wav2lip_gan.pth"

WAV2LIP_REF="${WAV2LIP_REF:-bac9a81e63ecc153202353372e5724b83d9e6322}"
if [ ! -d "$T/Wav2Lip" ]; then
  git clone --quiet https://github.com/Rudrabha/Wav2Lip "$T/Wav2Lip"
  git -C "$T/Wav2Lip" checkout --quiet "$WAV2LIP_REF"
fi

echo "==> Verifying pinned checksums"
shasum -a 256 -c - <<SUMS
cd49c94629c84c424b2c310552b9058bf95f531269c91e72fded668b0d5084cf  $M/translate/opus-en-es.zip
6fb4b3c3e6aa567f0a997b30855859cb81528ee8078802af439f7b2da0bf100f  $M/voice/WavLM-Large.pt
f924c7632c6eaf99004386d62293e124419e33582573552a6ae976eb88ed2dd5  $M/voice/prematch_g_02500000.pt
8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4  $M/face/yunet.onnx
ca9ab7b7b812c0e80a6e70a5977c545a1e8a365a6c49d5e533023c034d7ac3d8  $M/lipsync/wav2lip_gan.pth
SUMS

echo "==> Converting translation model to CTranslate2"
if [ ! -f "$M/translate/opus-en-es-ct2/model.bin" ]; then
  rm -rf "$M/translate/opus-en-es-raw"; mkdir -p "$M/translate/opus-en-es-raw"
  unzip -oq "$M/translate/opus-en-es.zip" -d "$M/translate/opus-en-es-raw"
  "$ROOT/backend/.venv/bin/ct2-opus-mt-converter" --model_dir "$M/translate/opus-en-es-raw" \
    --output_dir "$M/translate/opus-en-es-ct2" --quantization int8 --force
  cp "$M/translate/opus-en-es-raw/"{source,target}.spm "$M/translate/opus-en-es-ct2/"
fi
(cd "$M" && find . -type f \( -name '*.pt' -o -name '*.pth' -o -name '*.onnx' -o -name 'model.bin' \) -exec shasum -a 256 {} \; > SHA256SUMS)
echo "All models ready in $M"
