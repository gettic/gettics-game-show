// Tiny JSON reader/writer for the serial link (one JSON object per line, PROTOCOL.md A1).
#pragma once
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace gsb {

struct JVal {
  enum Kind { NUL, BOOL, NUM, STR, ARR, OBJ };
  Kind k = NUL;
  bool b = false;
  double num = 0;
  bool isInt = false;   // number without fraction/exponent that fits in long long
  long long i = 0;
  std::string s;
  std::vector<JVal> a;
  std::vector<std::pair<std::string, JVal>> o;

  const JVal* get(const char* key) const;   // object member or nullptr
  bool isStr() const { return k == STR; }
  bool isNum() const { return k == NUM; }
};

// Parses a whole line. Depth is limited to 8. Returns false on any syntax error or trailing text.
bool jsonParse(const std::string& text, JVal& out);

std::string jsonEscape(const std::string& s);   // with the quotes

// Builds one JSON object, in insertion order.
class JObj {
 public:
  JObj() : s_("{") {}
  JObj& str(const char* k, const std::string& v);
  JObj& num(const char* k, long long v);
  JObj& boolean(const char* k, bool v);
  JObj& null(const char* k);
  JObj& raw(const char* k, const std::string& json);   // already-encoded value
  std::string done() const { return s_ + "}"; }

 private:
  void key(const char* k);
  std::string s_;
  bool first_ = true;
};

std::string jsonIntList(const std::vector<uint16_t>& v);   // [1,2,3]

}  // namespace gsb
