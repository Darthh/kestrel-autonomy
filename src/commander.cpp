#include "kestrel/commander.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <iterator>
#include <regex>
#include <set>
#include <sstream>

#include "kestrel/json.hpp"
#include "kestrel/math.hpp"

namespace kestrel::commander {
namespace {

using std::string;

constexpr auto kFlags = std::regex::ECMAScript | std::regex::icase | std::regex::optimize;

constexpr std::array<const char*, 19> kUnits = {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
                                    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"};
constexpr std::array<const char*, 8> kTens = {"twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"};

// The first `n` of a list of words, as alternatives.
template <class Words>
string anyOf(const Words& words, std::size_t n) {
  string all = words[0];
  for (std::size_t i = 1; i < n; ++i) all += string("|") + words[i];
  return all;
}
string lower(string s) {
  for (char& c : s)
    if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
  return s;
}
string replaceAll(string s, const string& from, const string& to) {
  for (std::size_t at = 0; (at = s.find(from, at)) != string::npos; at += to.size()) s.replace(at, from.size(), to);
  return s;
}
// As JavaScript writes a number: the fewest digits that read back as the same one.
string number(double v) {
  char text[32];
  for (int digits = 15; digits <= 17; ++digits) {
    std::snprintf(text, sizeof text, "%.*g", digits, v);
    if (std::strtod(text, nullptr) == v) break;
  }
  return text;
}

double valueOf(const string& words) {
  const string s = lower(replaceAll(words, ",", ""));
  if (s.find_first_of("0123456789") != string::npos) return std::strtod(s.c_str(), nullptr);
  if (s.find("hundred") != string::npos) return 100;
  double sum = 0;
  for (std::size_t from = 0; from < s.size();) {
    const std::size_t to = std::min(s.find_first_of(" -", from), s.size());
    const string word = s.substr(from, to - from);
    const auto ten = std::find(kTens.begin(), kTens.end(), word), unit = std::find(kUnits.begin(), kUnits.end(), word);
    if (ten != kTens.end()) sum += 20 + 10 * static_cast<double>(ten - kTens.begin());
    else if (unit != kUnits.end()) sum += 1 + static_cast<double>(unit - kUnits.begin());
    from = to + 1;
  }
  return sum;
}

enum class Setting { None, Goal, Area, Minutes, Coverage, Reserve, Count, Alt };

// The groups a phrase may name. std::regex has no names, so they are taken out of the phrase and their places kept.
enum Group { kBefore, kNumber, kAfter, kUnit, kMore, kPlace, kGroups };
constexpr std::array<const char*, kGroups> kGroupNames = {"before", "n", "after", "unit", "more", "place"};
using Groups = std::array<string, kGroups>;

struct Value {
  double n = 0.0;
  string word;  // of an objective or an area
  bool operator==(const Value& o) const { return n == o.n && word == o.word; }
};
using Read = std::function<Value(const Groups&)>;

struct Rule {
  Setting setting;
  std::regex phrase;
  std::array<std::size_t, kGroups> groups{};  // 0: it has no such group
  Read value;
  std::optional<std::regex> bounds;  // those that agree with the setting

  Rule(Setting to, string text, Read read = {}, const string& agree = "") : setting(to), value(std::move(read)) {
    std::size_t open = 0;
    for (std::size_t at = 0; (at = text.find('(', at)) != string::npos; ++at) {
      if (at > 0 && text[at - 1] == '\\') continue;
      if (text[at + 1] != '?') {
        ++open;
        continue;
      }
      if (text[at + 2] != '<') continue;
      const std::size_t close = text.find('>', at);
      const string name = text.substr(at + 3, close - at - 3);
      const auto known = std::find(kGroupNames.begin(), kGroupNames.end(), name);
      groups[static_cast<std::size_t>(known - kGroupNames.begin())] = ++open;
      text.erase(at + 1, close - at);
    }
    phrase = std::regex("(?:\\b|(?=-\\d))(?:" + text + ")(?!\\w)", kFlags);
    if (!agree.empty()) bounds = std::regex("(?:" + agree + ")", kFlags);
  }
};

Value word(const char* w) { return {0.0, w}; }
Value percent(const Groups& g) { return {valueOf(g[kNumber].empty() ? "one" : g[kNumber]), ""}; }
Value metres(const Groups& g) {
  const double n = percent(g).n;
  const bool feet = !g[kUnit].empty() && (g[kUnit][0] == 'f' || g[kUnit][0] == 'F');
  return {feet ? std::floor(0.3048 * n + 0.5) : n, ""};
}
string placeOf(const Groups& g) { return replaceAll(replaceAll(replaceAll(lower(g[kPlace]), "ern", ""), " ", ""), "-", ""); }
Value hours(const Groups& g, double minutes) { return {std::floor((60 * percent(g).n + minutes) * 100 + 0.5) / 100, ""}; }

// Earlier rules take their words first. A rule without a setting is a phrase that only looks like one, handed back whole.
std::vector<Rule> makeRules() {
  const string num = "(?:-?\\d+(?:,\\d{3})*(?:\\.\\d+)?|(?:an? |one )?hundred|(?:" + anyOf(kTens, kTens.size()) + ")(?:[ -](?:"
                     + anyOf(kUnits, 9) + "))?|" + anyOf(kUnits, kUnits.size()) + ")";
  const string floor = "at least|(?:no|not) less than|no fewer than|no lower than|(?:a )?minimum(?: of)?|or more|or better";
  const string over = "more than|over|above";
  const string ceiling = "at most|(?:no|not) more than|no longer than|no later than|no higher than|up to|(?:a )?max(?:imum)?(?: of)?|or less|or fewer";
  const string under = "less than|fewer than|under|below";
  const string bound = "(?:" + floor + "|" + over + "|" + ceiling + "|" + under + ")";
  const string B = "(?:(?<before>" + bound + ") )?", N = "(?<n>" + num + ")", P = N + " ?(?:%|percent|per cent)";
  const string M = "(?<unit>m|met(?:er|re)s?|ft|feet|foot)";
  const string T = "(?: (?<after>" + bound + "))?(?: (?:of|from|after) (?:launch|take-?off))?";
  const string cell = "(?:battery|charge|power)", side = "(?:north|south|east|west)(?:ern)?";
  const string people = "(?:people|persons?|hikers?|climbers?|swimmers?|survivors?|casualt(?:y|ies))", field = "(?:area|field|rectangle|region)";
  const string O = "(?: of the (?:survey |drawn )?(?:" + field + "|map))?";
  const string least = floor + "|" + over, most = ceiling + "|" + under, either = floor + "|" + ceiling;
  const Read half = [](const Groups& g) { return hours(g, 30); };
  const Read place = [](const Groups& g) { return Value{0.0, placeOf(g)}; };
  return {
      {Setting::None, "(?:start|launch|begin|take ?off|wait|delay|pause|every|each)\\w* (?:(?:in|for|at|with|by) )?(?:" + bound + " )?(?:" + num + "|half an|an) ?-?(?:%|percent|hours?|minutes?|mins?)"},
      {Setting::None, "(?:" + num + " ?(?:%|percent|m|minutes?|mins?)? (?:to|or|-|\xE2\x80\x93) |" + num + " and |\\d+ ?(?:-|\xE2\x80\x93) ?)" + num + " ?-?(?:%|[a-z]+)"},
      {Setting::None, side + "(?: (?:and|or) " + side + ")+ (?:half|halves|quarters?)|(?:north|south)[ -]?(?:east|west)(?:ern)? half"},
      {Setting::Reserve, "(?:with|keep(?:ing)?|leav(?:e|ing)|sav(?:e|ing)|hold(?:ing)?|maintain(?:ing)?|at|until|reserv(?:e|ing)) " + B + P + " (?:of )?(?:the |its )?" + cell + "(?: (?:left|remaining|(?:in )?reserve|to spare))?", percent, least},
      {Setting::Reserve, B + P + " (?:of )?(?:the |its )?(?:" + cell + " )?(?:left|remaining|(?:in )?reserve|to spare)", percent, least},
      {Setting::Reserve, "(?:" + cell + " )?reserve (?:(?:of|at|to|is) )?" + B + P, percent, least},
      {Setting::Reserve, "(?:when )?(?:the |its )?" + cell + " (?:(?:is at|at|is|hits|reaches|falls to) )?" + B + P, percent, least},
      {Setting::Goal, "(?:maintain|keep)(?:ing)?(?= (?:(?:the|full|" + bound + "|" + num + " ?(?:%|percent)) )*coverage)|keep(?:ing)?(?= .*\\bcovered)", [](const Groups&) { return word("maintain"); }},
      {Setting::Coverage, B + P + " (?:of )?(?:coverage|covered)(?: goal| target)?", percent, least},
      {Setting::Coverage, "coverage (?:goal |target )?(?:(?:of|to|at|is) )?" + B + P, percent, least},
      {Setting::Coverage, "(?:cover(?:ing)? )?" + B + P + " of(?: the map| (?!(?:the |its )?" + cell + ")|$)", percent, least},
      {Setting::Coverage, "cover(?:ing)? " + B + P, percent, least},
      {Setting::Coverage, "(?:full|complete) coverage", [](const Groups&) { return Value{100, ""}; }},
      {Setting::Minutes, B + "half(?: an)?[ -]hour" + T, [](const Groups&) { return Value{30, ""}; }, most},
      {Setting::Minutes, B + "three quarters of an hour" + T, [](const Groups&) { return Value{45, ""}; }, most},
      {Setting::Minutes, B + "(?:a )?quarter(?: of an)? hour" + T, [](const Groups&) { return Value{15, ""}; }, most},
      {Setting::Minutes, B + "(?:" + N + "|an) hours? and a half" + T, half, most},
      {Setting::Minutes, B + N + " and a half hours" + T, half, most},
      {Setting::Minutes, B + "(?:" + N + "|an)[ -]?(?:hours?|hrs?|h)(?: ?(?:and )?(?<more>" + num + ") ?(?:minutes?|mins?|m))?" + T,
       [](const Groups& g) { return hours(g, g[kMore].empty() ? 0 : valueOf(g[kMore])); }, most},
      {Setting::Minutes, B + N + "[ -]?(?:minutes?|mins?)" + T, percent, most},
      {Setting::Count, "(?:(?:launch|send)(?: with)? )?" + B + "(?:" + N + "|(?:a )?single)[ -]?(?:drones?|aircraft|uavs?|planes?|vehicles?)", percent, either},
      {Setting::Count, "(?:team|fleet|swarm) of " + B + N, percent, either},
      {Setting::Alt, "(?:altitude|height) (?:(?:of|to|at|is) )?" + B + N + "(?: ?-?" + M + ")?", metres, either},
      {Setting::Alt, "(?:at|from|fly|stay|climb to) " + B + N + " ?-?" + M + "(?: (?:altitude|high|up|above (?:base|launch|home)))?", metres, either},
      {Setting::Alt, B + N + " ?-?" + M + " (?:altitude|high|up|above (?:base|launch|home))", metres, either},
      {Setting::Alt, "(?<before>no (?:higher|lower) than) " + N + " ?-?" + M, metres, either},
      {Setting::Area, "(?<place>north|south|east|west)(?:ern)? half" + O, place},
      {Setting::Area, "(?<place>(?:north|south)[ -]?(?:east|west)(?:ern)?)(?: (?:quarter|corner|quadrant))?" + O, place},
      {Setting::Area, "(?<place>ne|nw|se|sw) (?:quarter|corner|quadrant)" + O,
       [](const Groups& g) {
         const string p = placeOf(g);
         return Value{0.0, string(p[0] == 'n' ? "north" : "south") + (p[1] == 'e' ? "east" : "west")};
       }},
      {Setting::Area, "(?:the|in) (?:cent(?:re|er)|middle)" + O, [](const Groups&) { return word("centre"); }},
      {Setting::Area, "(?:whole|entire|full|all(?: of)?(?: the)?) (?:survey )?(?:" + field + "|map)|everything|everywhere", [](const Groups&) { return word("whole"); }},
      {Setting::None, bound + " " + num},
      {Setting::Goal, "search[ -]and[ -]rescue|rescu(?:e|ing)|(?:for |find(?:ing)? )?(?:(?:the|any) )?(?:(?:missing|lost|stranded|injured) )?" + people, [](const Groups&) { return word("rescue"); }},
      {Setting::Goal, "inspect(?:ing|ion)?(?: of)?(?: the structure)?|(?:orbit|circl)(?:e|ing)?(?: the structure)?", [](const Groups&) { return word("inspect"); }},
      {Setting::Goal, "monitor(?:ing)?|watch(?:ing)?(?: over)?(?! out)|patrol(?:ling)?|keep(?:ing)? (?:an eye|watch) (?:on|over)", [](const Groups&) { return word("monitor"); }},
      {Setting::Goal, "(?:map|survey|scan)(?:p?ing)? (?:the )?(?:terrain|ground|surface|elevation)|terrain (?:map(?:ping)?|survey)|map(?:ping)?", [](const Groups&) { return word("terrain"); }},
      {Setting::Goal, "search(?:ing)?|look(?:ing)? for|survey(?:ing)?(?! " + field + "\\b)|scan(?:ning)?|sweep(?:ing)?|cover(?:ing)?", [](const Groups&) { return word("search"); }},
  };
}

// Whether a word changes no setting by itself.
bool plain(string w) {
  static const std::set<string> filler = {
      "", "a", "an", "the", "and", "then", "also", "only", "please", "just", "i", "id", "we", "us", "you", "it", "its", "that", "is", "are",
      "be", "to", "of", "in", "on", "for", "at", "by", "with", "within", "from", "over", "about", "around", "roughly", "approximately",
      "want", "would", "like", "need", "can", "could", "should", "must", "lets", "have", "make", "sure", "get", "go", "fly", "flying",
      "use", "using", "send", "do", "come", "back", "return", "returning", "home", "land", "landing", "finish", "finished", "done", "area",
      "field", "rectangle", "region", "survey", "coverage", "covered", "drones", "aircraft", "team", "fleet", "swarm", "mission", "drawn",
      "current"};
  for (const char* mark : {".", ":", "\"", "\xE2\x80\x9C", "\xE2\x80\x9D", "'", "(", ")", "\xE2\x80\x93", "\xE2\x80\x94", "-"}) w = replaceAll(w, mark, "");
  return filler.count(lower(w)) > 0;
}

// A refusal covers its clause; a condition, or a "do not" cut off by a comma, the rest of its sentence.
const char* const kRefusal =
    "\\b(?:do not|not|never|no|nor|without|avoid\\w*|except\\w*|exclud\\w*|skip\\w*|ignor\\w*|instead|rather than|away from|clear of|stay off|"
    "keep out|outside|cancel|stop|forget|cannot|(?:do|ca|wo)nt|\\w+n't)\\b(?! (?:more|less|fewer|longer|later|lower|higher) than)";
const char* const kCondition =
    "\\b(?:if|unless|once|in case|whenever|when(?! (?:the |its )?battery)|after(?! (?:launch|take)))\\b|"
    "^(?:please )?(?:do not|don't|never|not|no)$";

std::vector<string> split(const string& text, const std::regex& at) {
  return {std::sregex_token_iterator(text.begin(), text.end(), at, -1), std::sregex_token_iterator()};
}
string tidy(const string& piece) {
  std::istringstream words(piece);
  string all;
  for (string w; words >> w;) all += (all.empty() ? "" : " ") + w;
  return all;
}

string show(Setting setting, const Value& v) {
  const string n = number(v.n);
  switch (setting) {
    case Setting::Goal: {
      const std::array<std::pair<const char*, const char*>, 6> names = {{{"search", "Search area"}, {"monitor", "Monitor area"},
          {"inspect", "Inspect structure"}, {"rescue", "Search and rescue"}, {"maintain", "Maintain coverage"}, {"terrain", "Map terrain"}}};
      for (const auto& [goal, name] : names)
        if (v.word == goal) return name;
      return "";
    }
    case Setting::Area: {
      if (v.word == "whole") return "Whole survey area";
      if (v.word == "centre") return "Centre, half as long and half as wide";
      string name = v.word;
      name[0] = static_cast<char>(name[0] - 'a' + 'A');
      const bool quarter = name.size() > 5;
      if (quarter) name.insert(5, "-");
      return name + (quarter ? " quarter" : " half");
    }
    case Setting::Minutes: return n + " min";
    case Setting::Coverage:
    case Setting::Reserve: return n + "%";
    case Setting::Count: return n + " aircraft";
    case Setting::Alt: return n + " m above base";
    case Setting::None: break;
  }
  return "";
}

Rect partOf(const Rect& r, const string& name) {
  const auto [s, w, n, e] = r;
  if (name == "whole") return r;
  Rect share{0.25, 0.25, 0.75, 0.75};
  if (name != "centre") {
    const auto has = [&name](const char* side) { return name.find(side) != string::npos ? 0.5 : 0.0; };
    share = {has("north"), has("east"), 1 - has("south"), 1 - has("west")};
  }
  return {s + share[0] * (n - s), w + share[1] * (e - w), s + share[2] * (n - s), w + share[3] * (e - w)};
}

struct Found {
  Value value;
  string words;
};
using FoundBy = std::array<std::vector<Found>, 8>;  // by setting

struct Hit {
  Setting setting;
  Value value;
  std::size_t from, to;
};
constexpr char kRead = '\0', kRefused = '\x01';  // what stands for words that a rule has read, or refused

// The settings in a clause. `work` is the clause, where the rules mark the words they take.
std::vector<Hit> match(string& work) {
  static const std::vector<Rule> rules = makeRules();
  const auto cover = [&work](std::size_t from, std::size_t to, char mark) { std::fill(work.begin() + static_cast<std::ptrdiff_t>(from), work.begin() + static_cast<std::ptrdiff_t>(to), mark); };
  std::vector<Hit> hits;
  for (const Rule& rule : rules) {
    // All of a rule's matches, before the first is marked.
    const std::vector<std::smatch> matches(std::sregex_iterator(work.begin(), work.end(), rule.phrase), std::sregex_iterator());
    for (const std::smatch& m : matches) {
      Groups g;
      for (std::size_t i = 0; i < kGroups; ++i)
        if (rule.groups[i]) g[i] = m[rule.groups[i]].str();
      const auto from = static_cast<std::size_t>(m[0].first - work.begin()), to = from + static_cast<std::size_t>(m.length());
      const auto agrees = [&rule](const string& b) { return b.empty() || (rule.bounds && std::regex_match(b, *rule.bounds)); };
      const bool ok = rule.setting != Setting::None && agrees(g[kBefore]) && agrees(g[kAfter]);
      cover(from, to, ok ? kRead : kRefused);
      if (ok) hits.push_back({rule.setting, rule.value(g), from, to});
    }
  }
  // An unknown word straight after a value may change what it means: "at 60 m spacing".
  hits.erase(std::remove_if(hits.begin(), hits.end(), [&](const Hit& h) {
    if (h.setting == Setting::Goal) return false;
    const std::size_t next = work.find_first_not_of(" -", h.to);
    if (next == string::npos || work[next] == kRead || work[next] == kRefused) return false;
    const std::size_t end = work.find_first_of(string(" -\0\x01", 4), next);
    if (plain(work.substr(next, end - next))) return false;
    cover(h.from, h.to, kRefused);
    return true;
  }), hits.end());
  return hits;
}

// The words of a clause that no rule has read, without the plain ones round them.
void leftovers(const string& clause, const string& work, std::vector<string>& unread) {
  for (std::size_t from = 0; from < work.size();) {
    if (work[from] == kRead) {
      ++from;
      continue;
    }
    const std::size_t next = std::min(work.find(kRead, from), work.size());
    std::size_t to = next;
    const auto first = [&] { return work.substr(from, std::min(work.find(' ', from), to) - from); };
    while (from < to && plain(first())) from = std::min(from + first().size() + 1, to);
    while (from < to) {
      const std::size_t space = work.rfind(' ', to - 1);
      const std::size_t start = space == string::npos || space < from ? from : space + 1;
      if (!plain(work.substr(start, to - start))) break;
      to = start > from ? start - 1 : from;
    }
    if (from < to) unread.push_back(clause.substr(from, to - from));
    from = next;
  }
}

}  // namespace

Order readOrder(const string& text, const Rect& area) {
  static const std::regex sentences("[;!?\\n]+|\\.(?!\\d)", kFlags), pieces(",(?!\\d{3}\\b)|\\bbut\\b", kFlags);
  static const std::regex refusal(kRefusal, kFlags), condition(kCondition, kFlags);
  Order order;
  FoundBy found;
  string clean = replaceAll(replaceAll(text, "\xE2\x80\x99", "'"), "\xC2\xA0", " ");
  std::replace_if(clean.begin(), clean.end(), [](char c) { return c == kRead || c == kRefused; }, ' ');
  for (const string& sentence : split(clean, sentences)) {
    bool ended = false, refused = false;
    for (const string& piece : split(sentence, pieces)) {
      const string clause = tidy(piece);
      if (clause.empty()) continue;
      ended = ended || std::regex_search(clause, condition);
      if (ended || std::regex_search(clause, refusal)) {
        order.unread.push_back(clause);
        refused = true;
        continue;
      }
      string work = clause;
      const std::vector<Hit> hits = match(work);
      // "Avoid the jammer, the north half": still the list of things to avoid.
      refused = refused && std::all_of(hits.begin(), hits.end(), [](const Hit& h) { return h.setting == Setting::Area; });
      if (refused) {
        order.unread.push_back(clause);
        continue;
      }
      for (const Hit& h : hits) {
        auto& values = found[static_cast<std::size_t>(h.setting)];
        const string words = tidy(clause.substr(h.from, h.to - h.from));
        const auto same = std::find_if(values.begin(), values.end(), [&h](const Found& f) { return f.value == h.value; });
        if (same == values.end()) values.push_back({h.value, words});
        else same->words = words;
      }
      leftovers(clause, work, order.unread);
    }
  }
  constexpr std::array<std::pair<Setting, const char*>, 7> kSettings = {{{Setting::Goal, "Objective"}, {Setting::Area, "Area"},
      {Setting::Minutes, "Start return by"}, {Setting::Coverage, "Coverage goal"}, {Setting::Reserve, "Reserve"}, {Setting::Count, "Team"},
      {Setting::Alt, "Altitude"}}};
  for (const auto& [setting, name] : kSettings) {
    auto& values = found[static_cast<std::size_t>(setting)];
    const auto is = [](const char* goal) { return [goal](const Found& f) { return f.value.word == goal; }; };
    if (std::any_of(values.begin(), values.end(), is("rescue")))  // "search for missing hikers"
      values.erase(std::remove_if(values.begin(), values.end(), is("search")), values.end());
    if (values.size() != 1) {
      order.kept.emplace_back(name);
      if (values.empty()) continue;
      string clash = string(name) + ": ";
      for (const Found& f : values) clash += (&f == &values.front() ? "\xE2\x80\x9C" : " or \xE2\x80\x9C") + f.words + "\xE2\x80\x9D";
      order.clashes.push_back(clash);
      continue;
    }
    const Value& v = values.front().value;
    order.read.emplace_back(name, show(setting, v));
    switch (setting) {
      case Setting::Goal: order.goal = v.word; break;
      case Setting::Area: order.area = partOf(area, v.word); break;
      case Setting::Minutes: order.minutes = v.n; break;
      case Setting::Coverage: order.coverage = v.n; break;
      case Setting::Reserve: order.reserve = v.n; break;
      case Setting::Count: order.count = v.n; break;
      case Setting::Alt: order.alt = v.n; break;
      case Setting::None: break;
    }
  }
  return order;
}

string Order::json() const {
  std::ostringstream o;
  o << "{";
  if (goal) o << "\"goal\":" << jsonString(*goal) << ",";
  if (area) o << "\"area\":[" << number((*area)[0]) << "," << number((*area)[1]) << "," << number((*area)[2]) << "," << number((*area)[3]) << "],";
  for (const auto& [name, v] : {std::pair{"minutes", minutes}, {"coverage", coverage}, {"reserve", reserve}, {"count", count}, {"alt", alt}})
    if (v) o << "\"" << name << "\":" << number(*v) << ",";
  o << "\"read\":[";
  for (std::size_t i = 0; i < read.size(); ++i) o << (i ? "," : "") << "[" << jsonString(read[i].first) << "," << jsonString(read[i].second) << "]";
  const auto list = [&o](const char* name, const std::vector<string>& items) {
    o << "],\"" << name << "\":[";
    for (std::size_t i = 0; i < items.size(); ++i) o << (i ? "," : "") << jsonString(items[i]);
  };
  list("kept", kept);
  list("unread", unread);
  list("clashes", clashes);
  o << "]}";
  return o.str();
}

Sweep sweepFor(const Objective& objective, const Rect& area, double count, double alt, double visibility, double relief) {
  const string& goal = objective.goal;
  const bool repeated = goal == "maintain" || goal == "monitor";
  const auto [south, west, north, east] = area;
  const double width = east - west, window = 60 * objective.minutes;
  Sweep s;
  s.count = goal == "inspect" ? 1 : std::max(count, repeated ? 2.0 : 1.0);
  // Scale the footprint to stay inside the station's row limit. More overlap in mapping mode and at high coverage targets. Whole metres.
  const double overlap = (goal == "terrain" ? 0.95 : goal == "monitor" ? 1.07 : 1.08) - 0.003 * objective.coverage;
  const double swath = 2 * std::tan(40 * kPi / 180) * visibility * overlap;
  const double clearance = std::max(40.0, std::ceil(std::max(width / 47, 20.0) / swath));
  s.alt = std::max(std::min(alt, 150.0), std::ceil(relief + clearance));
  const double intervals = std::max(1.0, std::min({47.0, std::floor(width / 20), std::ceil(width / ((s.alt - relief) * swath))}));
  s.spacing = std::max({20.0, std::floor(width / intervals), std::floor(width / 48) + 1});
  const double rows = std::floor(width / s.spacing + 1e-9) + 1;
  const double pass = (rows * (north - south) + width) / (10 * s.count);
  s.passes = repeated ? std::min(4.0, std::max(2.0, std::floor((window - s.alt / 3) / pass))) : 1;
  return s;
}

}  // namespace kestrel::commander
