#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -n "${SUDO_USER:-}" ]]; then
  echo "تنبيه: لا تشغّل السكربت باستخدام 'sudo ./install.sh' حتى لا تُثبّت الإعدادات و yt-dlp داخل /root." >&2
  echo "شغّله مباشرة هكذا: ./install.sh (سيطلب sudo تلقائياً عند الحاجة)." >&2
  exit 1
fi

for required in "$REPO_DIR/bin/dn" "$REPO_DIR/bin/dn-proxy" "$REPO_DIR/bin/dn-drm" "$REPO_DIR/bin/dn-udemy" "$REPO_DIR/bin/dn-sr" "$REPO_DIR/bin/dn-cn" "$REPO_DIR/plugins/udemy-fix/yt_dlp_plugins/extractor/udemy_fix.py" "$REPO_DIR/config/aria2.conf.example" "$REPO_DIR/config/drm.json.example"; do
  if [[ ! -f "$required" ]]; then
    echo "خطأ: الملف المطلوب غير موجود: $required" >&2
    exit 1
  fi
done

echo "التحقق النحوي قبل التثبيت..."
bash -n "$REPO_DIR/install.sh"
bash -n "$REPO_DIR/bin/dn"
if command -v python3 >/dev/null 2>&1; then
  for pyfile in "$REPO_DIR/bin/dn-proxy" "$REPO_DIR/bin/dn-drm" "$REPO_DIR/bin/dn-udemy" "$REPO_DIR/bin/dn-sr" "$REPO_DIR/bin/dn-cn" "$REPO_DIR/bin/dn-coure" "$REPO_DIR/plugins/udemy-fix/yt_dlp_plugins/extractor/udemy_fix.py"; do
    python3 - "$pyfile" <<'PY'
import ast, sys
with open(sys.argv[1], "r", encoding="utf-8") as handle:
    ast.parse(handle.read(), filename=sys.argv[1])
PY
  done
fi

SUDO=""
if [[ "$EUID" -ne 0 ]]; then
  if ! command -v sudo >/dev/null 2>&1; then
    echo "خطأ: الأمر sudo غير متوفر. ثبّت sudo أو شغّل السكربت بصلاحية root." >&2
    exit 1
  fi
  SUDO="sudo"
fi

if command -v apt-get >/dev/null 2>&1; then
  echo "فحص وتثبيت الاعتماديات الأساسية..."
  # إذا فشل apt-get update بسبب مستودع خارجي (مثل GPG error)، نكمل التثبيت بدلاً من إيقاف السكربت.
  if ! $SUDO apt-get update; then
    echo "تحذير: فشل apt-get update جزئياً (غالباً بسبب مستودع خارجي غير موقّع). سيتم المتابعة لتثبيت الحزم المتاحة..." >&2
  fi
  MISSING_PKGS=()
  command -v aria2c >/dev/null 2>&1 || MISSING_PKGS+=(aria2)
  command -v curl >/dev/null 2>&1 || MISSING_PKGS+=(curl)
  command -v wget >/dev/null 2>&1 || MISSING_PKGS+=(wget)
  command -v git >/dev/null 2>&1 || MISSING_PKGS+=(git)
  command -v ffmpeg >/dev/null 2>&1 || MISSING_PKGS+=(ffmpeg)
  command -v python3 >/dev/null 2>&1 || MISSING_PKGS+=(python3)
  if command -v python3 >/dev/null 2>&1; then
    python3 -c 'import venv, ensurepip' >/dev/null 2>&1 || MISSING_PKGS+=(python3-venv)
  else
    MISSING_PKGS+=(python3-venv)
  fi
  if [[ ! -d /etc/ssl/certs ]]; then
    MISSING_PKGS+=(ca-certificates)
  fi
  if [[ "${#MISSING_PKGS[@]}" -gt 0 ]]; then
    $SUDO apt-get install -y "${MISSING_PKGS[@]}" || echo "تحذير: تعذّر تثبيت بعض الحزم تلقائياً: ${MISSING_PKGS[*]}" >&2
  else
    echo "جميع الحزم الأساسية مثبّتة مسبقاً."
  fi
else
  echo "تنبيه: مدير الحزم apt-get غير متوفر. تأكد من تثبيت: aria2 curl wget git ffmpeg python3" >&2
fi

if [[ ! -x "$HOME/.local/bin/yt-dlp" ]]; then
  echo "تثبيت أحدث نسخة من yt-dlp في ~/.local/bin..."
  mkdir -p "$HOME/.local/bin"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp" -o "$HOME/.local/bin/yt-dlp"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "$HOME/.local/bin/yt-dlp" "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"
  else
    echo "خطأ: يلزم وجود curl أو wget لتنزيل yt-dlp." >&2
    exit 1
  fi
  chmod +x "$HOME/.local/bin/yt-dlp"
fi


if ! command -v deno >/dev/null 2>&1 && [[ ! -x "$HOME/.deno/bin/deno" ]] && ! command -v node >/dev/null 2>&1; then
  echo "تثبيت بيئة JavaScript (nodejs/deno) لتجنّب تحذير yt-dlp..."
  if command -v apt-get >/dev/null 2>&1; then
    $SUDO apt-get install -y nodejs || true
  fi
  if ! command -v node >/dev/null 2>&1 && command -v curl >/dev/null 2>&1; then
    curl -fsSL https://deno.land/install.sh | sh -s -- -y >/dev/null 2>&1 || true
  fi
fi

ZOTIFY_VENV="${DN_ZOTIFY_VENV_DIR:-$HOME/.local/share/dn-cli/zotify-venv}"
if [[ ! -x "$ZOTIFY_VENV/bin/zotify" ]]; then
  echo "تثبيت محرك Spotify المباشر (zotify) في $ZOTIFY_VENV ..."
  if command -v python3 >/dev/null 2>&1 && command -v git >/dev/null 2>&1; then
    mkdir -p "$(dirname "$ZOTIFY_VENV")" || true
    if python3 -m venv "$ZOTIFY_VENV" >/dev/null 2>&1 \
      && "$ZOTIFY_VENV/bin/python" -m pip install --quiet --upgrade pip >/dev/null 2>&1; then
      "$ZOTIFY_VENV/bin/python" -m pip install --quiet --upgrade "git+https://github.com/Googolplexed0/zotify.git" \
        || echo "تحذير: تعذّر تثبيت zotify تلقائياً. ثبّته لاحقاً بـ: dn spotify --install-backend" >&2
    else
      echo "تحذير: تعذّر إنشاء بيئة zotify. ثبّتها لاحقاً بـ: dn spotify --install-backend" >&2
    fi
  else
    echo "تحذير: python3/git غير متوفرين لتثبيت zotify. ثبّته لاحقاً بـ: dn spotify --install-backend" >&2
  fi
fi

echo "تثبيت الأمر الموحّد dn في /usr/local/bin/ والمكوّنات الداخلية في /usr/local/share/dn-cli/bin/..."
$SUDO install -d -m 0755 /usr/local/share/dn-cli/bin
$SUDO install -m 0755 "$REPO_DIR/bin/dn" /usr/local/bin/dn
for helper in dn-proxy dn-drm dn-udemy dn-sr dn-cn dn-coure; do
  $SUDO install -m 0755 "$REPO_DIR/bin/$helper" "/usr/local/share/dn-cli/bin/$helper"
done

# أوامر منفصلة قديمة: أزلها ليبقى dn هو الأمر الوحيد الظاهر للمستخدم
for legacy in dn-drm dn-udemy dn-sr dn-cn dn-coure; do
  if [[ -e "/usr/local/bin/$legacy" || -L "/usr/local/bin/$legacy" ]]; then
    $SUDO rm -f "/usr/local/bin/$legacy"
  fi
done

echo "تثبيت إضافة Udemy في /usr/local/share/dn-cli/plugins..."
$SUDO install -d -m 0755 /usr/local/share/dn-cli/plugins/udemy-fix/yt_dlp_plugins/extractor
$SUDO install -m 0644 "$REPO_DIR/plugins/udemy-fix/yt_dlp_plugins/extractor/udemy_fix.py" \
  /usr/local/share/dn-cli/plugins/udemy-fix/yt_dlp_plugins/extractor/udemy_fix.py

# إزالة نسخة قديمة من dn في ~/.local/bin تسبق /usr/local/bin في PATH
for shadow_name in dn dn-proxy dn-drm dn-udemy dn-sr dn-coure dn-cn; do
  shadow_path="$HOME/.local/bin/$shadow_name"
  if [[ -e "$shadow_path" || -L "$shadow_path" ]]; then
    if [[ ! "$shadow_path" -ef "/usr/local/bin/$shadow_name" ]]; then
      rm -f "$shadow_path"
      echo "أُزيلت نسخة ظلّية قديمة: $shadow_path"
    fi
  fi
done

mkdir -p "$HOME/.config/aria2/sessions" "$HOME/.config/aria2/cdm"
chmod 700 "$HOME/.config/aria2/cdm" 2>/dev/null || true
if [[ ! -f "$HOME/.config/aria2/aria2.conf" ]]; then
  cp "$REPO_DIR/config/aria2.conf.example" "$HOME/.config/aria2/aria2.conf"
fi
if [[ ! -f "$HOME/.config/aria2/drm.json" ]]; then
  cp "$REPO_DIR/config/drm.json.example" "$HOME/.config/aria2/drm.json"
  chmod 600 "$HOME/.config/aria2/drm.json" 2>/dev/null || true
fi

if command -v python3 >/dev/null 2>&1; then
  DRM_VENV="$HOME/.local/share/dn-cli/venv"
  echo "تجهيز دعم DRM (pywidevine) في $DRM_VENV..."
  mkdir -p "$(dirname "$DRM_VENV")"
  if python3 -m venv "$DRM_VENV" >/dev/null 2>&1; then
    "$DRM_VENV/bin/python" -m pip install --upgrade pip >/dev/null 2>&1 || true
    if ! "$DRM_VENV/bin/python" -m pip install --upgrade pywidevine; then
      echo "تحذير: تعذّر تثبيت pywidevine حالياً. أعد المحاولة لاحقاً عبر: dn update drm" >&2
    fi
  else
    echo "تحذير: تعذّر إنشاء بيئة Python (ثبّت python3-venv). يمكنك تشغيل: dn update drm" >&2
  fi
fi

hash -r 2>/dev/null || true
echo "تم التثبيت بنجاح. الأمر الوحيد هو: dn"
echo "جرّب: dn list | dn sr \"<course>\" | dn cn \"<name>\" | dn udemy \"<course-url>\" | dn drm \"<url>\" | dn video \"<url>\" | dn audio \"<url>\" | dn file \"<url>\" | dn update"
