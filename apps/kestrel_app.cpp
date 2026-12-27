// kestrel_app: Kestrel as a Windows program. Its window holds the browser engine that Windows brings along (WebView2).
// The built site is in site.zip beside the program (python -m kestrel_tools.app writes it), mapped into memory. Requests to
// kestrel-autonomy.com are answered out of it, so the pages open without a network. What is not in there goes to the real
// site, above all /api/: the pages have that site's own address, so accounts, races and shared flights work as they do in
// a browser. For the same reason the program takes no other file than its own. The site is not in the program itself:
// Windows reads a new program from end to end before it lets it start, which took a quarter of a minute.
#include <windows.h>
// Needs windows.h first.
#include <dwmapi.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <wrl.h>

#include <WebView2.h>

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>

using Microsoft::WRL::Callback;
using Microsoft::WRL::ComPtr;

namespace {
constexpr std::wstring_view kSite = L"https://kestrel-autonomy.com/";
constexpr std::array<const wchar_t*, 4> kHeavy{L"live/beam.html", L"live/pilot.html", L"live/vbat.html", L"live/nav.html"};
constexpr UINT kTurn = 3000;  // milliseconds for each of them
constexpr COLORREF kGround = RGB(0x10, 0x17, 0x1a);  // the theme-color of the pages

/** The files of a zip that holds them uncompressed. */
class Pack {
 public:
  explicit Pack(const std::filesystem::path& path) {
    HANDLE file = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_FLAG_RANDOM_ACCESS, nullptr);
    if (file == INVALID_HANDLE_VALUE) throw std::runtime_error("The file site.zip is missing from Kestrel's folder. Install Kestrel again.");
    LARGE_INTEGER size{};
    GetFileSizeEx(file, &size);
    HANDLE mapping = CreateFileMappingW(file, nullptr, PAGE_READONLY, 0, 0, nullptr);
    const void* view = mapping ? MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, 0) : nullptr;  // for as long as the program runs
    if (!view) damaged();
    all_ = {static_cast<const char*>(view), static_cast<std::size_t>(size.QuadPart)};
    const std::size_t end = all_.size() - std::min<std::size_t>(22, all_.size());  // the closing record, without a comment
    if (number<std::uint32_t>(end) != 0x06054b50) damaged();
    std::size_t at = number<std::uint32_t>(end + 16);
    for (int left = number<std::uint16_t>(end + 10); left > 0; --left) {
      const std::size_t length = number<std::uint32_t>(at + 24), local = number<std::uint32_t>(at + 42);
      const std::size_t name = number<std::uint16_t>(at + 28);
      if (number<std::uint32_t>(at) != 0x02014b50 || number<std::uint16_t>(at + 10) != 0) damaged();
      files_[std::string(part(at + 46, name))] = part(local + 30 + number<std::uint16_t>(local + 26) + number<std::uint16_t>(local + 28), length);
      at += 46 + name + number<std::uint16_t>(at + 30) + number<std::uint16_t>(at + 32);
    }
  }

  /** The name and the content of what the site has at a path. As there, a folder is its index.html and pages go without their .html. */
  std::optional<std::pair<std::string, std::string_view>> find(const std::string& path) const {
    for (const char* rest : {"", "index.html", ".html"})
      if (const auto it = files_.find(path + rest); it != files_.end()) return std::pair(path + rest, it->second);
    return std::nullopt;
  }

 private:
  [[noreturn]] static void damaged() { throw std::runtime_error("The file site.zip in Kestrel's folder is damaged. Install Kestrel again."); }
  std::string_view part(std::size_t at, std::size_t length) const {
    if (at > all_.size() || length > all_.size() - at) damaged();
    return all_.substr(at, length);
  }
  template <typename T>
  T number(std::size_t at) const {
    T value{};
    std::memcpy(&value, part(at, sizeof(T)).data(), sizeof(T));
    return value;
  }
  std::string_view all_;
  std::unordered_map<std::string, std::string_view> files_;
};

const wchar_t* typeOf(std::string_view name) {
  constexpr std::array<std::pair<std::string_view, const wchar_t*>, 16> kTypes{{
      {".html", L"text/html; charset=utf-8"}, {".js", L"text/javascript; charset=utf-8"}, {".css", L"text/css; charset=utf-8"},
      {".json", L"application/json"}, {".wasm", L"application/wasm"}, {".svg", L"image/svg+xml"}, {".avif", L"image/avif"},
      {".webp", L"image/webp"}, {".png", L"image/png"}, {".jpg", L"image/jpeg"}, {".mp3", L"audio/mpeg"}, {".mp4", L"video/mp4"},
      {".woff2", L"font/woff2"}, {".txt", L"text/plain; charset=utf-8"}, {".md", L"text/markdown; charset=utf-8"}, {".xml", L"application/xml"},
  }};
  const std::string_view ending = name.substr(std::min(name.rfind('.'), name.size()));
  for (const auto& [known, type] : kTypes)
    if (ending == known) return type;
  return L"application/octet-stream";
}

/** A string that a WebView2 getter hands over. */
template <typename Getter>
std::wstring text(Getter&& getter) {
  LPWSTR raw = nullptr;
  if (FAILED(getter(&raw)) || !raw) return {};
  std::wstring out = raw;
  CoTaskMemFree(raw);
  return out;
}

bool startsWith(const std::wstring& s, std::wstring_view with) { return s.compare(0, with.size(), with) == 0; }

/** Open a page of another site in the person's own browser. */
void openOutside(const std::wstring& url) {
  if (startsWith(url, L"https://") || startsWith(url, L"http://")) ShellExecuteW(nullptr, L"open", url.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
}

class App {
 public:
  explicit App(const std::filesystem::path& zip) : zip_(zip), pack_(zip) {}

  void open(HINSTANCE instance) {
    WNDCLASSEXW kind{sizeof(kind)};
    kind.lpfnWndProc = [](HWND window, UINT message, WPARAM w, LPARAM l) -> LRESULT {
      auto* app = reinterpret_cast<App*>(GetWindowLongPtrW(window, GWLP_USERDATA));
      if (message == WM_DESTROY) PostQuitMessage(0);
      if (app && app->handle(message, l)) return 0;
      return DefWindowProcW(window, message, w, l);
    };
    kind.hInstance = instance;
    kind.hIcon = kind.hIconSm = LoadIconW(instance, MAKEINTRESOURCEW(1));
    kind.hCursor = LoadCursorW(nullptr, IDC_ARROW);
    kind.hbrBackground = CreateSolidBrush(kGround);
    kind.lpszClassName = L"Kestrel";
    RegisterClassExW(&kind);
    window_ = CreateWindowExW(0, kind.lpszClassName, L"Kestrel Autonomy", WS_OVERLAPPEDWINDOW, CW_USEDEFAULT, CW_USEDEFAULT, 1440, 900, nullptr, nullptr, instance, nullptr);
    SetWindowLongPtrW(window_, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(this));
    const BOOL dark = TRUE;
    DwmSetWindowAttribute(window_, DWMWA_USE_IMMERSIVE_DARK_MODE, &dark, sizeof(dark));
    ShowWindow(window_, SW_SHOWMAXIMIZED);

    PWSTR local = nullptr;
    SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &local);
    const std::wstring folder = std::wstring(local ? local : L".") + L"\\Kestrel";
    CoTaskMemFree(local);
    const HRESULT started = CreateCoreWebView2EnvironmentWithOptions(
        nullptr, folder.c_str(), nullptr,
        Callback<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>([this](HRESULT result, ICoreWebView2Environment* environment) {
          if (FAILED(result)) return missing(), S_OK;
          environment_ = environment;
          return environment->CreateCoreWebView2Controller(window_, Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>([this](HRESULT made, ICoreWebView2Controller* controller) {
                                                                      if (FAILED(made)) return missing(), S_OK;
                                                                      controller_ = controller;
                                                                      show();
                                                                      return S_OK;
                                                                    }).Get());
        }).Get());
    if (FAILED(started)) missing();
  }

 private:
  void missing() {
    MessageBoxW(window_, L"Kestrel needs Microsoft's WebView2 Runtime, which this PC does not have or could not start.\n\nIts download page opens now. Install it, then start Kestrel again.", L"Kestrel", MB_ICONERROR);
    openOutside(L"https://developer.microsoft.com/microsoft-edge/webview2/consumer/");
    DestroyWindow(window_);
  }

  bool handle(UINT message, LPARAM l) {
    if (!controller_) return false;
    if (message == WM_TIMER) {
      rehearse();
    } else if (message == WM_SIZE) {
      fit();
    } else if (message == WM_SETFOCUS) {
      controller_->MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);
    } else if (message == WM_MOVE) {
      controller_->NotifyParentWindowPositionChanged();
    } else if (message == WM_DPICHANGED) {
      const RECT& to = *reinterpret_cast<const RECT*>(l);
      SetWindowPos(window_, nullptr, to.left, to.top, to.right - to.left, to.bottom - to.top, SWP_NOZORDER | SWP_NOACTIVATE);
    } else {
      return false;
    }
    return true;
  }
  void fit() {
    RECT inside{};
    GetClientRect(window_, &inside);
    controller_->put_IsVisible(!IsIconic(window_));
    controller_->put_Bounds(inside);
  }

  /** Over the whole screen and back. */
  void fill(bool whole) {
    if (whole == whole_) return;
    whole_ = whole;
    if (whole) {
      GetWindowPlacement(window_, &before_);
      MONITORINFO screen{sizeof(screen)};
      GetMonitorInfoW(MonitorFromWindow(window_, MONITOR_DEFAULTTONEAREST), &screen);
      const RECT& r = screen.rcMonitor;
      SetWindowLongPtrW(window_, GWL_STYLE, WS_POPUP | WS_VISIBLE);
      SetWindowPos(window_, HWND_TOP, r.left, r.top, r.right - r.left, r.bottom - r.top, SWP_FRAMECHANGED);
    } else {
      SetWindowLongPtrW(window_, GWL_STYLE, WS_OVERLAPPEDWINDOW | WS_VISIBLE);
      SetWindowPlacement(window_, &before_);
      SetWindowPos(window_, nullptr, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED);
    }
  }

  void show() {
    controller_->get_CoreWebView2(&view_);
    ComPtr<ICoreWebView2Controller2> colored;
    if (SUCCEEDED(controller_.As(&colored))) colored->put_DefaultBackgroundColor({255, GetRValue(kGround), GetGValue(kGround), GetBValue(kGround)});
    fit();
    controller_->MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);

    serve(view_.Get(), true);
    view_->add_DocumentTitleChanged(Callback<ICoreWebView2DocumentTitleChangedEventHandler>([this](ICoreWebView2* view, IUnknown*) {
                                      return SetWindowTextW(window_, text([&](LPWSTR* to) { return view->get_DocumentTitle(to); }).c_str()), S_OK;
                                    }).Get(), nullptr);
    view_->add_ContainsFullScreenElementChanged(Callback<ICoreWebView2ContainsFullScreenElementChangedEventHandler>([this](ICoreWebView2* view, IUnknown*) {
                                                  BOOL whole = FALSE;
                                                  view->get_ContainsFullScreenElement(&whole);
                                                  return fill(whole), S_OK;
                                                }).Get(), nullptr);
    controller_->add_AcceleratorKeyPressed(Callback<ICoreWebView2AcceleratorKeyPressedEventHandler>([this](ICoreWebView2Controller*, ICoreWebView2AcceleratorKeyPressedEventArgs* args) {
                                             UINT key = 0;
                                             COREWEBVIEW2_KEY_EVENT_KIND kind{};
                                             args->get_VirtualKey(&key);
                                             args->get_KeyEventKind(&kind);
                                             if (key == VK_F11 && kind == COREWEBVIEW2_KEY_EVENT_KIND_KEY_DOWN) fill(!whole_), args->put_Handled(TRUE);
                                             return S_OK;
                                           }).Get(), nullptr);
    // Links to other sites belong in the person's browser. A page of Google's is the sign-in.
    const auto outside = [](const std::wstring& url) { return startsWith(url, L"http") && !startsWith(url, kSite) && !startsWith(url, L"https://accounts.google.com/"); };
    view_->add_NavigationStarting(Callback<ICoreWebView2NavigationStartingEventHandler>([outside](ICoreWebView2*, ICoreWebView2NavigationStartingEventArgs* args) {
                                    const std::wstring url = text([&](LPWSTR* to) { return args->get_Uri(to); });
                                    if (outside(url)) args->put_Cancel(TRUE), openOutside(url);
                                    return S_OK;
                                  }).Get(), nullptr);
    view_->add_NewWindowRequested(Callback<ICoreWebView2NewWindowRequestedEventHandler>([outside](ICoreWebView2*, ICoreWebView2NewWindowRequestedEventArgs* args) {
                                    const std::wstring url = text([&](LPWSTR* to) { return args->get_Uri(to); });
                                    if (outside(url)) args->put_Handled(TRUE), openOutside(url);
                                    return S_OK;
                                  }).Get(), nullptr);
    view_->Navigate((std::wstring(kSite) + L"live/").c_str());
    // Once for each version is enough: the engine keeps the shaders on disk.
    std::error_code none;
    if (std::filesystem::last_write_time(rehearsed(), none) < std::filesystem::last_write_time(zip_)) SetTimer(window_, 1, kTurn, nullptr);
  }

  /** A file among the engine's own that is as old as the last rehearsal. */
  std::filesystem::path rehearsed() const {
    ComPtr<ICoreWebView2Environment7> environment;
    environment_.As(&environment);
    return std::filesystem::path(text([&](LPWSTR* to) { return environment ? environment->get_UserDataFolder(to) : E_NOINTERFACE; })) / "rehearsed";
  }

  /** Open the heavy pages one after the other where nobody sees them, in a process of their own, and close them again. The
   *  graphics driver then has their shaders, which take it seconds the first time. Nothing they ask for leaves the PC. */
  void rehearse() {
    if (turn_ == kHeavy.size()) {
      KillTimer(window_, 1);
      stage_->Close();
      stage_.Reset();
      std::ofstream(rehearsed()) << "See rehearse() in apps/kestrel_app.cpp";
      return;
    }
    if (stage_) {
      ComPtr<ICoreWebView2> view;
      stage_->get_CoreWebView2(&view);
      view->Navigate((std::wstring(kSite) + kHeavy[turn_++]).c_str());
      return;
    }
    KillTimer(window_, 1);  // until the stage is there
    environment_->CreateCoreWebView2Controller(HWND_MESSAGE, Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>([this](HRESULT made, ICoreWebView2Controller* controller) {
                                                               if (FAILED(made)) return S_OK;
                                                               stage_ = controller;
                                                               stage_->put_Bounds({0, 0, 640, 360});
                                                               ComPtr<ICoreWebView2> view;
                                                               stage_->get_CoreWebView2(&view);
                                                               serve(view.Get(), false);
                                                               SetTimer(window_, 1, kTurn, nullptr);
                                                               return rehearse(), S_OK;
                                                             }).Get());
  }

  void serve(ICoreWebView2* view, bool online) {
    view->AddWebResourceRequestedFilter((std::wstring(kSite) + L"*").c_str(), COREWEBVIEW2_WEB_RESOURCE_CONTEXT_ALL);
    view->add_WebResourceRequested(Callback<ICoreWebView2WebResourceRequestedEventHandler>([this, online](ICoreWebView2*, ICoreWebView2WebResourceRequestedEventArgs* args) { return answer(args, online); }).Get(), nullptr);
  }

  /** Give a page a file of the pack. Other requests go to the network, or nowhere if the page is not `online`. */
  HRESULT answer(ICoreWebView2WebResourceRequestedEventArgs* args, bool online) {
    ComPtr<ICoreWebView2WebResourceRequest> request;
    args->get_Request(&request);
    const std::wstring url = text([&](LPWSTR* to) { return request->get_Uri(to); });
    if (!startsWith(url, kSite)) return S_OK;
    const bool get = text([&](LPWSTR* to) { return request->get_Method(to); }) == L"GET";
    std::string path;
    for (std::size_t i = kSite.size(); i < url.size() && url[i] != L'?' && url[i] != L'#'; ++i) path += url[i] < 128 ? static_cast<char>(url[i]) : '?';
    const auto found = get ? pack_.find(path) : std::nullopt;
    // gate.js counts the minutes that someone has used Kestrel for.
    const bool nowhere = !online && (!found || path == "gate.js");
    if (!found && !nowhere) return S_OK;
    auto [name, data] = nowhere ? std::pair<std::string, std::string_view>() : *found;

    std::wstring headers = std::wstring(L"Accept-Ranges: bytes\r\nContent-Type: ") + typeOf(name);
    int status = nowhere ? 404 : 200;
    // Players of sound and film ask for a part.
    ComPtr<ICoreWebView2HttpRequestHeaders> asked;
    request->get_Headers(&asked);
    BOOL partly = FALSE;
    asked->Contains(L"Range", &partly);
    unsigned long long from = 0, to = 0;
    if (partly && !data.empty()) {
      const std::wstring range = text([&](LPWSTR* out) { return asked->GetHeader(L"Range", out); });
      const int read = swscanf_s(range.c_str(), L"bytes=%llu-%llu", &from, &to);
      if (read >= 1 && from < data.size()) {
        to = read == 2 ? std::min<unsigned long long>(to, data.size() - 1) : data.size() - 1;
        headers += L"\r\nContent-Range: bytes " + std::to_wstring(from) + L"-" + std::to_wstring(to) + L"/" + std::to_wstring(data.size());
        data = data.substr(static_cast<std::size_t>(from), static_cast<std::size_t>(to >= from ? to - from + 1 : 0));
        status = 206;
      }
    }
    ComPtr<IStream> body;
    body.Attach(SHCreateMemStream(reinterpret_cast<const BYTE*>(data.data()), static_cast<UINT>(data.size())));
    ComPtr<ICoreWebView2WebResourceResponse> response;
    environment_->CreateWebResourceResponse(body.Get(), status, status == 206 ? L"Partial Content" : status == 404 ? L"Not Found" : L"OK", headers.c_str(), &response);
    return args->put_Response(response.Get());
  }

  std::filesystem::path zip_;
  Pack pack_;
  HWND window_ = nullptr;
  bool whole_ = false;
  WINDOWPLACEMENT before_{sizeof(before_)};
  ComPtr<ICoreWebView2Environment> environment_;
  ComPtr<ICoreWebView2Controller> controller_;
  ComPtr<ICoreWebView2> view_;
  // For rehearse().
  ComPtr<ICoreWebView2Controller> stage_;
  std::size_t turn_ = 0;
};
}  // namespace

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE, PWSTR, int) {
  SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
  if (FAILED(CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED))) return 1;
  try {
    std::array<wchar_t, 32768> self{};
    GetModuleFileNameW(nullptr, self.data(), static_cast<DWORD>(self.size()));
    App app(std::filesystem::path(self.data()).replace_filename("site.zip"));
    app.open(instance);
    MSG message{};
    while (GetMessageW(&message, nullptr, 0, 0) > 0) {
      TranslateMessage(&message);
      DispatchMessageW(&message);
    }
  } catch (const std::exception& e) {
    MessageBoxA(nullptr, e.what(), "Kestrel", MB_ICONERROR);
    return 1;
  }
  return 0;
}
