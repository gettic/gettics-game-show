#include "gsb_json.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace gsb {

const JVal* JVal::get(const char* key) const {
  if (k != OBJ) return nullptr;
  for (const auto& kv : o)
    if (kv.first == key) return &kv.second;
  return nullptr;
}

namespace {

struct P {
  const char* p;
  const char* e;
  void ws() {
    while (p < e && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')) p++;
  }
  bool lit(const char* w) {
    size_t n = strlen(w);
    if ((size_t)(e - p) < n || memcmp(p, w, n) != 0) return false;
    p += n;
    return true;
  }
  static void utf8(std::string& out, unsigned cp) {
    if (cp < 0x80) out += (char)cp;
    else if (cp < 0x800) { out += (char)(0xC0 | (cp >> 6)); out += (char)(0x80 | (cp & 0x3F)); }
    else if (cp < 0x10000) {
      out += (char)(0xE0 | (cp >> 12)); out += (char)(0x80 | ((cp >> 6) & 0x3F)); out += (char)(0x80 | (cp & 0x3F));
    } else {
      out += (char)(0xF0 | (cp >> 18)); out += (char)(0x80 | ((cp >> 12) & 0x3F));
      out += (char)(0x80 | ((cp >> 6) & 0x3F)); out += (char)(0x80 | (cp & 0x3F));
    }
  }
  bool hex4(unsigned& v) {
    if (e - p < 4) return false;
    v = 0;
    for (int i = 0; i < 4; i++) {
      char c = *p++;
      v <<= 4;
      if (c >= '0' && c <= '9') v |= (unsigned)(c - '0');
      else if (c >= 'a' && c <= 'f') v |= (unsigned)(c - 'a' + 10);
      else if (c >= 'A' && c <= 'F') v |= (unsigned)(c - 'A' + 10);
      else return false;
    }
    return true;
  }
  bool str(std::string& out) {
    if (p >= e || *p != '"') return false;
    p++;
    while (p < e) {
      char c = *p++;
      if (c == '"') return true;
      if ((unsigned char)c < 0x20) return false;
      if (c != '\\') { out += c; continue; }
      if (p >= e) return false;
      char x = *p++;
      switch (x) {
        case '"': out += '"'; break;
        case '\\': out += '\\'; break;
        case '/': out += '/'; break;
        case 'b': out += '\b'; break;
        case 'f': out += '\f'; break;
        case 'n': out += '\n'; break;
        case 'r': out += '\r'; break;
        case 't': out += '\t'; break;
        case 'u': {
          unsigned v;
          if (!hex4(v)) return false;
          if (v >= 0xD800 && v < 0xDC00) {
            unsigned lo;
            if (e - p < 6 || p[0] != '\\' || p[1] != 'u') return false;
            p += 2;
            if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
            v = 0x10000 + ((v - 0xD800) << 10) + (lo - 0xDC00);
          }
          utf8(out, v);
          break;
        }
        default: return false;
      }
    }
    return false;
  }
  bool num(JVal& v) {
    const char* s = p;
    bool frac = false;
    if (p < e && *p == '-') p++;
    if (p >= e || !(*p >= '0' && *p <= '9')) return false;
    while (p < e && *p >= '0' && *p <= '9') p++;
    if (p < e && *p == '.') {
      frac = true; p++;
      if (p >= e || !(*p >= '0' && *p <= '9')) return false;
      while (p < e && *p >= '0' && *p <= '9') p++;
    }
    if (p < e && (*p == 'e' || *p == 'E')) {
      frac = true; p++;
      if (p < e && (*p == '+' || *p == '-')) p++;
      if (p >= e || !(*p >= '0' && *p <= '9')) return false;
      while (p < e && *p >= '0' && *p <= '9') p++;
    }
    std::string t(s, p);
    v.k = JVal::NUM;
    v.num = strtod(t.c_str(), nullptr);
    if (!frac && t.size() <= 18) { v.isInt = true; v.i = strtoll(t.c_str(), nullptr, 10); }
    return true;
  }
  bool val(JVal& v, int depth) {
    if (depth > 8) return false;
    ws();
    if (p >= e) return false;
    char c = *p;
    if (c == '{') {
      p++; v.k = JVal::OBJ; ws();
      if (p < e && *p == '}') { p++; return true; }
      for (;;) {
        ws();
        std::string key;
        if (!str(key)) return false;
        ws();
        if (p >= e || *p != ':') return false;
        p++;
        JVal child;
        if (!val(child, depth + 1)) return false;
        v.o.emplace_back(std::move(key), std::move(child));
        ws();
        if (p < e && *p == ',') { p++; continue; }
        if (p < e && *p == '}') { p++; return true; }
        return false;
      }
    }
    if (c == '[') {
      p++; v.k = JVal::ARR; ws();
      if (p < e && *p == ']') { p++; return true; }
      for (;;) {
        JVal child;
        if (!val(child, depth + 1)) return false;
        v.a.push_back(std::move(child));
        ws();
        if (p < e && *p == ',') { p++; continue; }
        if (p < e && *p == ']') { p++; return true; }
        return false;
      }
    }
    if (c == '"') { v.k = JVal::STR; return str(v.s); }
    if (lit("true")) { v.k = JVal::BOOL; v.b = true; return true; }
    if (lit("false")) { v.k = JVal::BOOL; v.b = false; return true; }
    if (lit("null")) { v.k = JVal::NUL; return true; }
    return num(v);
  }
};

}  // namespace

bool jsonParse(const std::string& text, JVal& out) {
  out = JVal();
  P p{text.data(), text.data() + text.size()};
  if (!p.val(out, 0)) return false;
  p.ws();
  return p.p == p.e;
}

std::string jsonEscape(const std::string& s) {
  std::string o = "\"";
  for (unsigned char c : s) {
    switch (c) {
      case '"': o += "\\\""; break;
      case '\\': o += "\\\\"; break;
      case '\n': o += "\\n"; break;
      case '\r': o += "\\r"; break;
      case '\t': o += "\\t"; break;
      default:
        if (c < 0x20) {
          char b[7];
          snprintf(b, sizeof b, "\\u%04x", c);
          o += b;
        } else {
          o += (char)c;
        }
    }
  }
  return o + "\"";
}

void JObj::key(const char* k) {
  if (!first_) s_ += ',';
  first_ = false;
  s_ += '"';
  s_ += k;
  s_ += "\":";
}
JObj& JObj::str(const char* k, const std::string& v) { key(k); s_ += jsonEscape(v); return *this; }
JObj& JObj::num(const char* k, long long v) {
  key(k);
  char b[24];
  snprintf(b, sizeof b, "%lld", v);
  s_ += b;
  return *this;
}
JObj& JObj::boolean(const char* k, bool v) { key(k); s_ += v ? "true" : "false"; return *this; }
JObj& JObj::null(const char* k) { key(k); s_ += "null"; return *this; }
JObj& JObj::raw(const char* k, const std::string& json) { key(k); s_ += json; return *this; }

std::string jsonIntList(const std::vector<uint16_t>& v) {
  std::string s = "[";
  for (size_t i = 0; i < v.size(); i++) {
    if (i) s += ',';
    s += std::to_string(v[i]);
  }
  return s + "]";
}

}  // namespace gsb
