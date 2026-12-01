# Kế hoạch tách UI thành bộ component dùng chung

**Ngày nghiên cứu:** 2026-12-01 (Asia/Saigon).\
**Trạng thái:** ĐỀ XUẤT KIẾN TRÚC — chưa di chuyển mã, chưa tạo repo/package, chưa phát hành.\
**Baseline:** `nh-router` `0.5.20`, commit `b7c7630d4ee3a919db435b9ac04c4c376b8c5c1b`.\
**Phạm vi phiên này:** nghiên cứu mã nguồn, lập kế hoạch, kiểm chứng baseline và cập nhật tài liệu.

## 1. Quyết định đề xuất

Tạo **một dự án riêng tên làm việc `nh-ui`**, dùng npm workspaces, có hai package runtime:

- **`@nh/ui`**: nền tảng thiết kế và component dùng được trong nhiều sản phẩm, không biết Router, HTTP endpoint, user workspace hay draft routing.
- **`@nh/router-ui`**: component và composition đặc thù Router; phụ thuộc `@nh/ui`, nhận dữ liệu/hành động qua hợp đồng do ứng dụng truyền vào.

Tên repo, npm scope và đường dẫn là tên làm việc; chưa kiểm tra quyền sở hữu tên trên registry và chưa chọn public/private registry. Có thể triển khai, kiểm thử và đóng gói local trước khi chốt kênh phát hành.

**Đưa đủ 31 component hiện có sang dự án mới**, nhưng phân lớp chúng thay vì biến toàn bộ component nghiệp vụ thành API của bộ chuẩn. `nh-router/ui` trở thành ứng dụng tiêu thụ package. Bộ chuẩn bao gồm CSS/tokens, icon, hỗ trợ accessibility, tài liệu, catalog tương tác, test và quy trình release, không chỉ các class custom element.

Giữ Lit 3, TypeScript, Light DOM và tag `nh-*` trong lần tách đầu. Không đổi framework, không đưa Shadow DOM vào, không redesign giao diện cùng lúc. Đóng băng hợp đồng hiện tại trước; cải tiến API phải có adapter và ca hồi quy.

**Giả định phạm vi:** các dự án web hoặc giao diện chạy trong WebView. Chưa có bằng chứng rằng mọi dự án của chủ sở hữu đều dùng Lit, cùng browser matrix hoặc cùng bundler; vì vậy không tuyên bố hỗ trợ mọi framework hay giao diện native ngay ở bản đầu.

## 2. Bằng chứng từ mã nguồn hiện tại

### 2.1. Stack và cách build

| Hạng mục | Quan sát | Hệ quả cho việc tách |
|---|---|---|
| Package ứng dụng | `ui/package.json`: `nh-router-ui`, `private: true`, version `0.5.20` | Chưa phải thư viện có hợp đồng publish |
| Runtime trong manifest | `lit: ^3.2.1`, `lucide: ^0.460.0` | Đây là khoảng phiên bản khai báo, không phải tuyên bố phiên bản mới nhất |
| Build | `tsc && vite build`; hai HTML entry `index.html`, `showcase.html` | Cần build thư viện riêng; không phát hành bundle ứng dụng |
| TypeScript | `noEmit: true`, ES2022, decorators hiện hành của repo | Cần cấu hình emit JS + `.d.ts`; giữ tương thích decorators trong lần đầu |
| Styling | Light DOM, tokens/animation toàn cục, component tự đăng ký stylesheet | CSS và thứ tự nạp là một phần của public contract |
| Showcase | Registry có 30 mục; component `filter-bar` nằm ở Logs | Catalog mới phải kiểm kê đủ 31, không dùng 30 tab làm số lượng component |
| Test hiện chạy | 43 file, 206 Vitest PASS; `tsc --noEmit` PASS | Đây là baseline ứng dụng, chưa chứng minh package độc lập hoạt động |

Nguồn nội bộ: [`ui/package.json`](../../ui/package.json), [`ui/vite.config.ts`](../../ui/vite.config.ts), [`ui/tsconfig.json`](../../ui/tsconfig.json), [`showcase-data.ts`](../../ui/src/showcase/showcase-data.ts), [`ui/AGENTS.md`](../../ui/AGENTS.md).

### 2.2. Các điểm không thể giải quyết bằng copy thư mục

| Mã | Bằng chứng đã đọc | Việc cần xử lý |
|---|---|---|
| C01 | `lib/theme.ts` nhập `getUserStorageKey`, nghe `nh-user-changed` | Tách áp dụng theme khỏi persistence theo user; ứng dụng giữ storage key và sự kiện user |
| C02 | `common/collapsible/nh-collapsible.ts` đọc/ghi localStorage theo user và nghe `nh-user-changed` | Primitive nhận `open`/phát `nh-toggle`; adapter Router giữ hành vi và khóa lưu cũ |
| C03 | `app/command-palette/nh-command-palette.ts` gọi `apiGet/apiPost/apiDelete`, dùng `draft-store` | Chuyển cả palette hiện tại vào package Router; inject service qua interface, không kéo HTTP client vào bộ chuẩn |
| C04 | `lib/toast-bus.ts` chứa cả toast lẫn `navigateTo`/`LogViewMode` | Chỉ tách transport toast; navigation và kiểu màn hình ở phía Router |
| C05 | `common/table/nh-table.ts:89` liệt kê cả `nh-assign-cell`, `nh-tag-chip`… để chặn click hàng | Đây là coupling theo tag, không phải bảng gọi toast. Thiết kế opt-out/hook chung cho cell tương tác, giữ adapter selector cũ đến khi test đủ |
| C06 | `logs/turn-row` dùng `lib/limit-usage`; `attempt-list` dùng formatter error stage/bridge; `path-cell` mô tả đường routing | Đặt ở Router package; không để core phụ thuộc domain formatter/type |
| C07 | `logs/filter-bar/nh-logs-filter-bar.types.ts` chứa cả lưu preset qua `getUserStorageKey` | Tách type/biến đổi thuần khỏi persistence, host truyền preset/storage adapter |
| C08 | `dashboard/chart/nh-chart.ts` có mode `requests/tokens`, cache %, p50/p95, dữ liệu token và nhãn Router | Giữ chart hiện tại ở Router package. Chỉ chiết xuất chart primitive tổng quát khi có nhu cầu thứ hai thực tế |
| C09 | `tokens.css` lẫn màu semantic với `--chain-*`, cache và topbar; chứa scrollbar và dialog toàn cục | Phân tách foundation / component / Router / global opt-in, không phát hành nguyên file như token thuần |
| C10 | `animation.css` tác động `dialog`, `[popover]`, root View Transition, live rows, toast, skeleton | Đưa hiệu ứng về đúng owner; ứng dụng tự chọn animation cấp trang |
| C11 | `app.css` có `.sr-only`, reset, layout và override `.nh-table__td`, `.nh-path-cell`, `.nh-turn-row` | Lập bảng ownership CSS trước khi bỏ app stylesheet khỏi fixture; bảo toàn density hiện tại |
| C12 | `common/button/index.ts` dùng cờ module `stylesRegistered`, bật trước khi inject; catch không tạo `<style>` fallback | Thiết kế đăng ký style theo Document, chỉ ghi nhận sau thành công; test fallback thật và CSP |
| C13 | `@customElement(...)` đăng ký tag khi import class | Tách entry đăng ký khỏi entry class/type; chặn duplicate definition có chẩn đoán, kiểm thử side effects của package |
| C14 | `body`, `footer`, `actions`, table cell render… dùng Lit `TemplateResult` | Web Component không tự làm rich-content API trở nên độc lập framework. Phải ghi rõ hợp đồng Lit và có lộ trình adapter |
| C15 | `lib/icons.ts` dựng SVG bằng template Lit; manifest có `lucide` nhưng file này không import package đó | Kiểm kê nguồn gốc/license và usage trước khi quyết định dependency; không mặc định kéo cả icon package vào core |
| C16 | `masked-secret/nh-masked-secret.ts:215` đặt `value` trong `.sr-only` khi có plaintext | Không coi che bằng CSS là xóa dữ liệu; kiểm thử riêng component độc lập và hợp đồng reveal/copy/clear của host, không chỉ dựa vào screen test |

Các nguồn hỗ trợ: [`components/`](../../ui/src/components/), [`theme.ts`](../../ui/src/lib/theme.ts), [`toast-bus.ts`](../../ui/src/lib/toast-bus.ts), [`icons.ts`](../../ui/src/lib/icons.ts), [`tokens.css`](../../ui/src/styles/tokens.css), [`animation.css`](../../ui/src/styles/animation.css), [`app.css`](../../ui/src/styles/app.css).

### 2.3. Quy chuẩn hiện hữu phải được bảo toàn

[`COMPONENT-DEV-GUIDE.md`](COMPONENT-DEV-GUIDE.md) hiện xác định component phục vụ một website, không phải framework tổng quát. Kế hoạch này đề xuất mở rộng mục tiêu đó; chưa tự sửa quy chuẩn triển khai hiện tại. Khi bắt đầu migration, tạo guide riêng cho `nh-ui` và cập nhật liên kết/ranh giới tại Router.

Giữ: một folder/component, Light DOM, tag/file dễ tìm, native controls, token CSS, reduced-motion, trạng thái/props/events có đặc tả, quy trình từng atom. Trạng thái `APPROVED` của bản trong Router là bằng chứng lịch sử; bản package phải được nghiệm thu lại. Không thêm Vitest chỉ để khóa cấu trúc folder — guide hiện tại đã loại cách làm này; ưu tiên test hành vi và public package.

## 3. Phạm vi toàn bộ UI

| Nhóm tài sản | Đích đến | Ranh giới |
|---|---|---|
| 31 folder component, styles, helpers, spec, SVG snapshot | Hai package và tài liệu tương ứng trong `nh-ui` | Ma trận ở §4; bảo toàn provenance và Git history nếu khả thi |
| Palette, font, typography, spacing, radius, motion, a11y utility | Foundation trong `@nh/ui` | Không chứa chain, model, credential, prompt hay giá VND mặc định |
| Token/state Router, limit-usage UI, bridge/error badge format | `@nh/router-ui` | Chỉ mang phần presentation/kiểu view-model cần thiết |
| Icon SVG và metadata | Module icon nội bộ dùng chung trong `@nh/ui` | Không tạo package icon riêng trước khi có lý do; giữ attribution/license |
| Showcase + spec chức năng + design snapshot | `apps/catalog` và docs package | Đủ 31 nguồn gốc, có trạng thái hỗ trợ và demo composition |
| CSS-only: scrollbar (§M), tooltip/chip/quy ước khác (§I), card/row/grid/stack, skeleton/live state | Phân loại core helper, Router pattern hoặc app layout | Phải có owner rõ; không tính chúng thành component custom element giả |
| App shell, điều hướng 5 màn hình, REST/SSE, user workspace, auth, active draft, URL/deep-link, cache màn hình | Ở `nh-router/ui` | Đây là orchestration/dữ liệu ứng dụng; dùng component từ package |
| System Tray native và backend | Ngoài phạm vi thư viện web | Không tuyên bố chuyển chúng thành Web Component |

Kết thúc migration: `nh-router/ui/src/components` không còn implementation riêng của 31 component. Re-export shim được phép trong giai đoạn chuyển tiếp và phải có checklist xóa. Screen vẫn giữ composition riêng của màn hình; pattern nào thực sự tái sử dụng được mới trở thành API có đặc tả.

## 4. Ma trận 31 component

**Ký hiệu:** `U` = `@nh/ui` sau khi gỡ coupling, `R` = `@nh/router-ui`. Giai đoạn đầu có **21 U + 10 R = 31**. Vị trí folder hiện tại không quyết định mức độ dùng chung.

| # | Folder hiện tại dưới `ui/src/components/` | Đích | Công việc trước khi coi là package chuẩn |
|---|---|---|---|
| 01 | `common/button` | U | Native button, icon contract, aria forwarding; registration/style độc lập |
| 02 | `common/badge` | U | Tách variant semantic khỏi alias chain/Router nếu có; giữ alias ở compat |
| 03 | `common/form-field` | U | FormData/submit/reset/label/validation, disabled/read-only; giữ giá trị và events |
| 04 | `common/segmented` | U | Option và label độc lập domain; keyboard/selection, không nhúng allow/block vào core |
| 05 | `common/table` | U | Generic row/column, hợp đồng renderer Lit, row interaction opt-out, sort và density |
| 06 | `common/toast` | U | Transport/host có scope, teardown, aria-live; tách navigation khỏi bus |
| 07 | `common/empty-state` | U | Nhãn/icon/action có thể cấu hình, fallback text |
| 08 | `common/dialog` | U | Native dialog, focus/close/animation; rich content ownership, không mở trước render |
| 09 | `common/popover` | U | Native feature detection, keyboard/dismiss/position fallback có test |
| 10 | `common/collapsible` | U | Bỏ phụ thuộc user storage khỏi primitive; lane tone và persistence ở adapter |
| 11 | `common/loading` | U | Skeleton/spinner và delay độc lập app, cleanup timer, labels |
| 12 | `common/process-bar` | U | Bước/trạng thái truyền qua props; nhãn và icon cấu hình được |
| 13 | `common/note-box` | U | Semantic tone, title/content/action; không tự quyết chính sách app |
| 14 | `common/select` | U | Options/value qua props, keyboard/focus/disabled, form behavior có tài liệu |
| 15 | `common/quick-filter` | U | Hiển thị và phát intent; host quyết định lọc local/server và trạng thái URL |
| 16 | `providers/external-link` | U | URL/label và hành vi mở link; không import cấu hình provider |
| 17 | `providers/masked-secret` | U | Contract reveal/copy/clear, clipboard failure, timer, nội dung a11y; host thực thi quyền truy cập |
| 18 | `providers/danger-zone` | U | Confirmation/intent, busy/error controlled; không tự gọi endpoint xóa |
| 19 | `providers/quota-bar` | U | Giá trị/limit/unit/formatter truyền vào; không gắn pricing/provider vào core |
| 20 | `logs/tag-chip` | U | Text/tone/action chung; Router giữ hành vi ghi tag request |
| 21 | `logs/pagination` | U | Page/pageSize/total, locale labels, loading intent; giữ compatibility event mới có dòng |
| 22 | `providers/oauth-row` | R | Giữ account/status/action hiện hành; chỉ tách account-row chung khi consumer thứ hai xác nhận |
| 23 | `dashboard/chart` | R | Giữ metric/token/cache chart; geometry thuần có thể là phần dùng chung sau, không phát triển chart framework ngay |
| 24 | `app/command-palette` | R | Inject command/draft/navigation services; generic command-menu là phần chiết xuất sau |
| 25 | `studio/leg-card` | R | View-model leg/capability, drag/select intents, không nhập state singleton |
| 26 | `studio/error-script-dialog` | R | Schema bước/error script và validation presentation; host giữ commit/API |
| 27 | `logs/path-cell` | R | View-model đường routing; navigation event, không quyết URL Router |
| 28 | `logs/turn-row` | R | Turn/token/cost/limit/session formatter thuộc Router; giữ event drill-down |
| 29 | `logs/attempt-list` | R | Attempt/error stage/bridge badge, data và action do host cung cấp |
| 30 | `clients/assign-cell` | R | Template/client assignment props/events; mutation qua host |
| 31 | `logs/filter-bar` | R | Filter schema, facets, export/preset intent; storage và HTTP do host quản lý |

Các số 22–24 vẫn được chuyển hết sang dự án mới. Chúng chưa trở thành dependency bắt buộc của mọi ứng dụng chỉ vì có khả năng tổng quát hóa trong tương lai.

## 5. Cấu trúc dự án đích

Cây dưới đây là đề xuất, chưa phải đường dẫn đã tạo:

```text
nh-ui/
  package.json                  npm workspaces; lockfile duy nhất
  packages/
    ui/
      src/
        foundation/             theme primitives, locale, style registration
        components/<name>/      class, style, helpers có trách nhiệm rõ
        icons/
        styles/                 tokens, motion, optional utilities/reset
      docs/components/<name>/   spec, design snapshot, usage, a11y
      tests/                    behavioral tests theo component
      package.json              exports, files, peerDependencies, sideEffects
      tsconfig.build.json
    router-ui/
      src/components/<name>/
      src/contracts/            Router view-model và injected service interfaces
      src/styles/               Router tokens/patterns; không import app.css
      docs/
      tests/
      package.json
  apps/catalog/                 Vite; demo độc lập, không cần backend Router
  fixtures/html/                consumer dist/tarball; module script và DOM events
  fixtures/lit/                 rich-content và composition bằng Lit
  docs/                         migration, tokens, compatibility, release
```

Chưa tạo `@nh/tokens`, `@nh/icons`, CLI generator, framework plugin, hoặc Storybook chỉ để có nhiều package. Giữ Vite catalog hiện có làm điểm xuất phát, loại dependency ứng dụng và thêm `filter-bar`. Chỉ thêm tooling khi gate cụ thể đòi hỏi.

### 5.1. Chiều phụ thuộc

```mermaid
flowchart TD
    APP[nh-router UI: screens, API, SSE, user state] --> R[@nh/router-ui]
    APP --> U[@nh/ui]
    R --> U
    OTHER[Dự án thứ hai] --> U
    CAT[Catalog độc lập] --> R
    CAT --> U
```

Không có cạnh `@nh/ui -> @nh/router-ui`, package -> `nh-router/ui/src`, hoặc package -> app singleton. `@nh/router-ui` cũng không fetch ngầm: ứng dụng cung cấp adapter cho endpoint, quyền, lifecycle và error reporting. View-model có thể phản ánh Router domain nhưng không nhập toàn bộ API client/store của consumer.

## 6. Public API và tương thích

### 6.1. Hợp đồng phiên bản đầu

- Giữ tag `nh-*`, tên class, props/events và `.detail` đang được consumer dùng; ghi manifest bề mặt public trước khi di chuyển. Không đổi tên đồng thời với đổi nguồn import.
- Props primitive ánh xạ HTML attribute được; object/array/callback truyền qua DOM property. CamelCase có attribute kebab-case khi public HTML contract cần nó.
- Giữ `nh-*` events đã có; không phát thêm native `change/input` trùng lặp chỉ để thuận wrapper. Ghi rõ event gốc/host event, bubbling, cancelability, payload và controlled/uncontrolled behavior.
- Cấm package tự import `/api`, draft store, URL router, user event, active-user key hay app bootstrap. Persistence mặc định do host quản lý; compatibility adapter Router giữ nguyên dữ liệu lưu hiện hữu.
- Rich content dùng Lit `TemplateResult` vẫn được hỗ trợ cho consumer Lit ở lần đầu. Với Light DOM, không hứa `<slot>` projection như Shadow DOM. Nếu mở thêm DOM node/renderer API, phải mô tả quyền sở hữu node, update/dispose và kiểm thử; không nhận ReactNode rồi ép sang Lit template.
- Dữ liệu, labels, locale và number formatter truyền qua cấu hình có scope. Giữ `vi-VN`/nội dung hiện tại làm fallback tương thích; core không hardcode tiền VND, token hay chain label.

### 6.2. Entry, đăng ký tag và CSS

Public entry dự kiến: `@nh/ui/button`, `@nh/ui/dialog`, `@nh/ui/table`, `@nh/ui/theme`, `@nh/ui/styles/tokens.css`; package Router có subpath tương tự. Khai báo `exports` và type declaration tương ứng; không cho consumer deep-import vào source/build internals. Theo tài liệu Node [S2], `exports` xác định các entry mà package cho phép truy cập.

Tách entry class/type không tự đăng ký và entry browser đăng ký component. Entry đăng ký chỉ kéo dependency thực sự của component; không để import một button kéo palette, chart hay toàn bộ Router package. Có thể có `register-all` opt-in cho demo, không dùng làm default của consumer.

Đăng ký idempotent với cùng implementation. Nếu tag đã do bản khác sở hữu, báo xung đột có hướng dẫn dedupe thay vì lặng lẽ dùng class không tương thích. Giữ một version `nh-*` trong mỗi document; không hứa chạy hai major có cùng tag cạnh nhau. Pin dependency và peer range tương thích để tránh duplicate Lit/UI.

Stylesheet registration dùng trạng thái theo `Document`, xử lý reconnect/adoption, không chỉ một boolean toàn module. Chỉ đánh dấu thành công sau khi stylesheet thực sự được gắn; có `<style>` fallback và đường nonce cho CSP khi cần. Không tái sử dụng constructed stylesheet trái document. Feature chưa hỗ trợ phải đi qua fallback được kiểm thử.

Khai báo `sideEffects` theo đúng entry đăng ký/style thay vì đặt blanket `false`. Đánh giá trên production consumer build để chứng minh CSS/đăng ký không bị tree-shake; hướng dẫn bundler chính thức giải thích rủi ro CSS side effects [S3].

### 6.3. Framework support có điều kiện nghiệm thu

| Consumer | Mức cam kết ban đầu | Điều kiện |
|---|---|---|
| Lit + TypeScript | Đường sử dụng chính | Rich-content contract, declarations và composition fixtures pass |
| HTML/JS thuần | Props/attributes/DOM events cơ bản | Fixture browser dùng dist; không phụ thuộc runtime của Router; không đồng nghĩa mọi renderer đều không cần Lit |
| React | Chưa tuyên bố hoàn chỉnh | Khi có dự án React thực tế, thử `@lit/react` hoặc adapter mỏng; kiểm chứng object props/custom events/types và rich content trước khi release hỗ trợ [S4] |
| Vue | Chưa tuyên bố hoàn chỉnh | Khi có consumer Vue, cấu hình `isCustomElement`, kiểm chứng DOM property và events; không yêu cầu viết lại bằng Vue [S5] |
| SSR/hydration | Không thuộc cam kết `0.1` | Browser entry được ghi rõ; ứng dụng SSR dùng client-only import cho đến khi có thiết kế/test SSR riêng |

Không thêm dependency adapter/polyfill vào phiên nghiên cứu. Không dùng thông tin framework hỗ trợ native custom elements làm bằng chứng rằng API `TemplateResult` của thư viện đã tương thích mọi framework.

## 7. CSS, theme và tài sản thiết kế

### 7.1. Phân tầng CSS

1. **Foundation tokens:** màu, typography, spacing, radius, elevation, motion. Tên mới dùng namespace `--nh-*`; giữ giá trị hình ảnh hiện tại.
2. **Component tokens/styles:** selector có root `.nh-<component>`/tag tương ứng, không tác động selector trần của app. Công bố các biến được phép override; markup nội bộ không mặc nhiên là stable API.
3. **Utilities opt-in:** visually-hidden, layout helpers, scrollbar, reset tối thiểu. Không thay global `body/html/*` chỉ vì host import button.
4. **Router theme/patterns:** chain/capability/cache/limit và view overrides đã phân loại; nằm trong Router package hoặc màn hình tương ứng.
5. **App effects:** root View Transition, topbar, màn hình Logs, user switcher và navigation ở consumer.

Trong lần tách đầu, giữ compatibility stylesheet cho biến cũ `--surface`, `--text`, `--dur-*`… tại Router. Thứ tự chuyển: giữ giá trị -> chuyển component dùng `--nh-*` -> host map theme -> xóa alias khi không còn consumer. Viết mapping theo chiều rõ ràng, không tạo vòng `var()`; kiểm tra cả override cũ của app và theme mới trong cùng fixture.

Không đưa toàn bộ `app.css` vào core để làm test xanh. Mỗi selector, keyframe, `.sr-only` và kiểu dense table phải có owner; `.nh-table__td` override cấp màn hình cần trở thành token/density prop hoặc Router CSS có phạm vi.

### 7.2. Theme và typography

Theme core chỉ áp dụng lựa chọn light/dark/system vào root được chỉ định; không chọn active user, không đăng ký storage toàn app một cách ngầm định. Adapter Router giữ `getUserStorageKey`, `nh-user-changed`, meta và khóa hiện có. Test hai vùng theme cùng trang, overlay/toast theo đúng root, đổi system preference và user switch không rò trạng thái.

Giữ Inter với system fallback và font mono cho code; thư viện không tự tải Google Fonts hoặc ghi đè `html` font-size. Font asset nếu phân phối phải có license tương ứng. Giữ hỗ trợ zoom/OS text scale, `rem`, forced-colors, contrast và reduced-motion theo đặc tả hiện tại.

### 7.3. Trình duyệt và accessibility

Kế thừa nguyên tắc Baseline/fallback của [`UI-SPEC.md`](UI-SPEC.md); chốt browser matrix ở P0. Bộ nghiệm thu đề xuất Chromium, Firefox và WebKit, gồm fallback khi thiếu tính năng mới. Không kết luận popover, anchor positioning, focusgroup, invoker command hoặc starting-style có mặt trên mọi browser chỉ vì Chromium hiện tại có.

Dùng native button/input/table/dialog/details; kiểm chứng focus và Escape/restore focus, aria labels/live regions, tab/arrow keys, disabled/busy/empty/error/loading, native form submit/reset. Giữ native table cho dữ liệu bảng; không thêm ARIA grid nếu chưa xây dựng keyboard model tương ứng.

Thử desktop và 390px, light/dark, text zoom 200%, reduced-motion, nested interactive controls trong bảng, coarse pointer với target tối thiểu 44px theo quy chuẩn nội bộ. Catalog phải đặt biến thể có/không icon/badge cùng hàng; chênh lệch cạnh trên không quá 1px trong trường hợp so sánh được thiết kế cùng baseline. Screen reader và thiết bị cảm ứng thật là gate riêng; không dùng jsdom hoặc giả lập viewport để tuyên bố đã nghiệm thu chúng.

## 8. Build, phân phối và quản trị release

- Dùng npm workspaces vì consumer hiện đang dùng npm; không đổi package manager kèm migration. Giữ version toolchain tương thích baseline trước, không nâng major Vite/Lit/TypeScript trong cùng bước.
- Runtime library: ESM JS + `.d.ts` + CSS và tài sản cần thiết; có `exports`, `files`, license/notice, source map policy và README. Dùng cấu hình `tsc` emit riêng và bước copy asset đơn giản; Vite tiếp tục phục vụ catalog. Chỉ dùng thêm bundler khi fixture chứng minh cần.
- Dùng `lit` peer dependency với dải tương thích đã test và dev dependency để build/test thư viện; `@nh/router-ui` khai báo peer dependency `@nh/ui` tương thích. Không bundle bản Lit riêng vào mỗi component.
- Khởi đầu hai package theo **fixed version `0.1.0`** để đơn giản migration. `nh-router` vẫn có version sản phẩm riêng. Không lấy version app `0.5.20` làm version thư viện.
- Tạo tarball bằng `npm pack`; consumer fixture và Router phải thử chính tarball, không chỉ workspace symlink. File build, types, CSS và notice phải thực sự nằm trong gói; dùng `npm pack --dry-run` để kiểm kê, `--ignore-scripts` khi chỉ muốn liệt kê trước release [S6].
- Giai đoạn migration pin chính xác version/tarball; không dùng dependency `file:../nh-ui/src` ở bản phát hành và không trỏ thẳng branch động. Lockfile phải tái tạo được bản đã nghiệm thu.
- Release notes ghi thay đổi API, events, CSS token/selector, browser support và hướng dẫn nâng cấp. Breaking change cần migration guide dù vẫn đang `0.x`; chưa phát hành `1.0` cho đến khi có ít nhất hai consumer thực tế đã vượt gate.
- Kênh public/private/registry nội bộ là lựa chọn triển khai sau; không publish hoặc gửi package ra ngoài trong phiên nghiên cứu. Local tarball đủ cho pilot.

## 9. Lộ trình triển khai và gate

**Ước lượng có điều kiện:** 14–23 ngày kỹ thuật cho một người hiểu repo, gồm catalog, package infrastructure, chuyển 31 component và hai consumer; chưa gồm xây mới chart engine, hỗ trợ mọi framework, SSR hay thay đổi design. Đây là khoảng lập kế hoạch, không phải thời gian đo. Sau pilot phải ước lượng lại dựa trên số coupling thực tế.

| Pha | Công việc cụ thể | Đầu ra / điều kiện qua pha | Ước lượng |
|---|---|---|---|
| P0 — Khóa phạm vi | Chốt target web, inventory 31 + CSS/assets; manifest props/events/types/tokens; chọn app thứ hai và browser matrix; ghi screenshot các màn hình hiện tại | 31/31 có owner/đích đến; contract baseline; danh sách unsupported; không còn mục CSS vô chủ | 1–2 ngày |
| P1 — Tạo nền dự án | Repo/workspaces, hai package, emit/declarations/exports, style registration, token compat, catalog/fixtures, license | Pack/install được; HTML và Lit fixture chạy không cần backend; core không nhập Router | 2–3 ngày |
| P2 — Pilot nhỏ | Theo từng atom: button -> badge -> dialog; chuyển spec/test/demo, stylesheet fallback, registration, typings; Router dùng tarball pilot qua shim | Light/dark/mobile/focus ổn định; CSS không mất trong production build; dialog không giật khi mở/đóng; rollback pin đã thử | 2–3 ngày |
| P3 — Chuyển core còn lại | Chuyển 18 U còn lại, mỗi atom một chu trình; ưu tiên form/select/table/collapsible/toast và persistence adapter | 21/21 U dùng độc lập; table composition không bắn click sai; screen behavior và state user còn nguyên | 4–6 ngày |
| P4 — Chuyển Router package | Chuyển 10 R; inject service cho palette/presets/actions, giữ Router view-model; catalog dùng fixture data | 31/31 implementation ngoài Router; demo nghiệp vụ không gọi endpoint thật; app adapters có test | 3–5 ngày |
| P5 — Nghiệm thu reuse và đóng migration | App thứ hai dùng ít nhất button/form/dialog/table; kiểm tra artifact, cross-browser, license/docs; bỏ shim/local copy sau khi pass; tag release | Hai consumer dùng gói đã pack, release `0.1.0`; đúng version trong lockfile; rollback có hướng dẫn | 2–4 ngày |

Các pha là nhóm kế hoạch; khi thực hiện vẫn tuân thủ quy tắc từng atom của `ui/AGENTS.md`, không gộp nhiều atom thành một lượt code không kiểm chứng.

### 9.1. Ticket đầu tiên có thể giao ngay

**`UI-EXTRACT-001 — Pilot package + nh-button`**, sau P0: tạo repo riêng và package contract, chuyển duy nhất button cùng styles/spec/test; tách entry class và registration, bảo toàn nhãn/variant/size/nh-click, demo HTML + Lit, tarball install vào Router qua re-export shim. Không đồng thời đổi tất cả import.

Acceptance: không cần `app.css` để button đúng hình; `shadowRoot === null`; keyboard/disabled/event pass; style fallback hoạt động; production import giữ CSS; hai lần register không lỗi khi cùng class; conflict bản khác có thông báo; Router button hiện tại không đổi public behavior. Khi đụng source Router phải bump version/rebuild/guard như §11. Chưa bắt đầu ticket trong phiên lập kế hoạch.

### 9.2. Những việc chưa cần quyết định để nghiên cứu tiếp

Tên npm scope, registry, công khai mã và tên thương hiệu chưa khóa. Chọn default local/private trong pilot, không publish. App thứ hai/framework thực tế phải xác định trước gate P5; nếu chưa có, package chỉ được ghi experimental/pilot, không báo đã đạt mục tiêu dùng cho toàn bộ dự án.

## 10. Chiến lược migration và rollback

1. Ghi baseline contract/screenshot/state trước khi chuyển component; không thay data thật để tạo demo.
2. Phát hành tarball pilot; thêm dependency chính xác vào Router. Giữ import cũ bằng shim re-export và import style đúng một nơi.
3. Với mỗi atom, thay implementation bằng shim sau khi package test + Router test pass. Không load đồng thời bản local và package có cùng tag.
4. Chuyển các consumer import sang public subpath theo nhóm đã nghiệm thu; adapter tại Router giữ navigation/API/storage behavior.
5. Dùng lockfile và artifact đã kiểm thử; xóa shim, dead CSS/helper chỉ sau khi không còn reference và visual gate pass. Không giữ hai bản source để sửa song song.
6. Rollback một atom bằng pin lại package artifact tốt trước hoặc khôi phục nhóm thay đổi tương ứng từ commit baseline, đồng thời phục hồi shim/import/lockfile và rebuild UI. Không hứa chỉ đổi version là đủ nếu đã đổi import/API; mỗi bước phải có commit/phạm vi đảo tương ứng khi người dùng yêu cầu commit.

Không sửa backend routing, payload, prompt prefix, key/leg selection hay database trong kế hoạch này. Khi triển khai adapter vẫn phải giữ nguyên hợp đồng dữ liệu; package UI không có quyền thay đổi routing/cache policy.

## 11. Kiểm thử, tiêu chí hoàn thành và version rule

### 11.1. Test theo lớp

| Lớp | Kiểm chứng cần có | Không được suy diễn |
|---|---|---|
| Component unit | Props/events/states, lifecycle reconnect/disconnect, timer/listener cleanup, form/keyboard, disabled, theme scope | jsdom không thay browser layout/top-layer |
| Package contract | Exports/typecheck từ consumer, tarball contents, production registration/CSS, không deep import/consumer source, dependency graph | Source unit pass không chứng minh publish artifact đúng |
| Browser/catalog | Chromium/Firefox/WebKit theo matrix, 390px, theme, zoom, reduced-motion, fallback, table composition, console errors | Một ảnh screenshot không chứng minh a11y hoàn chỉnh |
| Router integration | 5 screens, command palette/API intent, navigation, user persistence/cross-tab, Logs filters/export/drill-down, show/close dialog | Catalog mock không chứng minh API thật đã tích hợp |
| Consumer thứ hai | Import từ artifact; tạo form/table/dialog thực tế; không copy app.css/tokens/store Router | Hai fixture trong một repo không được đếm thành hai sản phẩm thực tế |

Không đặt test chỉ kiểm tra tên/thư mục. Có thể kiểm tra forbidden dependency/public exports bằng build hoặc phân tích import có mục tiêu; gate kiểm chứng hợp đồng kiến trúc, không khóa cách sắp file không cần thiết. Không bỏ assertion/skip để đạt green; `0 tests ran` là fail cho code change.

### 11.2. Definition of done

- [ ] 31/31 component đã có chủ sở hữu trong repo mới; không còn implementation trùng tại consumer.
- [ ] 21 core không nhập Router/API/user store; 10 Router components dùng injected service thay app singleton.
- [ ] Tokens, icon, motion, CSS-only helpers, license, spec và SVG đều được kiểm kê/di chuyển hoặc ghi rõ owner giữ lại.
- [ ] Mỗi component có public API docs, examples, a11y và trạng thái hỗ trợ; catalog hiển thị đủ 31 nguồn gốc.
- [ ] Light DOM được bảo toàn; stylesheet theo Document/fallback/CSP và duplicate registration có test.
- [ ] Các control trong table không kích hoạt sai row action; form, overlay, clipboard/reveal lifecycle và storage adapter có hồi quy.
- [ ] Không thay giao diện/behavior Router ngoài migration đã ghi nhận; 5 màn hình và command palette qua visual/integration gate.
- [ ] HTML/Lit fixtures dùng artifact; browser matrix đã test hoặc giới hạn hỗ trợ ghi tường minh.
- [ ] Có consumer sản phẩm thứ hai, tarball/release pin, changelog, migration guide và rollback đã thử.
- [ ] Loại bỏ shim/unused CSS có bằng chứng; version sản phẩm và version package được phân biệt.

### 11.3. Quy tắc phiên bản trong quá trình thực hiện

Phiên hiện tại chỉ sửa Markdown, giữ nguyên `0.5.20` và không rebuild `ui/dist/`.

Mỗi phiên migration chạm `ui/src/**`, `ui/package.json` hay source Router vẫn áp dụng rule gốc: bump version app đồng bộ `app/__init__.py`, `pyproject.toml`, `ui/package.json` và docs liên quan; rebuild UI; chạy `tests/test_design_spec.py`. Version thư viện tăng theo thay đổi package, không buộc trùng version Router. Không lấy việc code đã chuyển sang repo mới làm lý do bỏ guard ở consumer.

## 12. Kết quả kiểm chứng phiên nghiên cứu

Thực hiện ngày **2026-12-01**, trên working tree đang có thay đổi từ trước; không revert hoặc commit các thay đổi đó.

| Lệnh | Kết quả |
|---|---|
| Tại `ui`: `npm test -- --reporter=dot` | **43 file / 206 test PASS**, Vitest `2.1.9`, duration `34.86s`; có thông báo Lit dev mode, không phải production build |
| Tại `ui`: `node_modules/.bin/tsc --noEmit` | **PASS**, exit `0` |
| Tại gốc: `C:\Python314\python.exe -m pytest -v tests/test_design_spec.py` | **15/15 PASS**, `2.86s`, gồm guard đồng bộ version |
| `git diff --check` và kiểm tra Markdown có mục tiêu | **PASS**; 31 dòng ánh xạ = 21 U + 10 R; các liên kết nội bộ trong bốn tài liệu thay đổi đều tồn tại |

Chưa chạy build phát hành mới, chưa nghiệm thu browser lại, chưa tạo package hay adapter, chưa kiểm thử trên repo thứ hai, chưa nghiệm thu thiết bị thật/screen reader. Không dùng trạng thái `31 APPROVED` lịch sử hoặc baseline 206 test để tuyên bố đã đạt các gate đó.

## 13. Nguồn tham chiếu và Modern Web Guidance

### 13.1. Nguồn nội bộ

- [`COMPONENT-DEV-GUIDE.md`](COMPONENT-DEV-GUIDE.md), [`COMPONENTS.md`](COMPONENTS.md), [`UI-SPEC.md`](UI-SPEC.md): chuẩn hiện hữu, thông số và giới hạn triển khai.
- [`ui/AGENTS.md`](../../ui/AGENTS.md), [`ui/src/components/`](../../ui/src/components/), [`ui/src/__tests__/`](../../ui/src/__tests__/): inventory và hợp đồng hành vi.
- [`ui/src/styles/`](../../ui/src/styles/), [`ui/src/lib/`](../../ui/src/lib/), [`ui/src/showcase/`](../../ui/src/showcase/): tài sản và coupling ngoài component folder.
- Graphify `ngohuunam/nh-router` được tra trước tìm kiếm text; snapshot commit trùng HEAD nêu đầu tài liệu. Các kết luận coupling nêu ở §2 còn được đối chiếu file trực tiếp.

### 13.2. Tài liệu chính thức đã đối chiếu ngày 2026-12-01

- **[S1] Lit — Publishing:** https://lit.dev/docs/tools/publishing/ — hướng dẫn package JS/TypeScript, entry công khai và dependencies. Thiết kế hai package và thứ tự migration là đề xuất riêng từ codebase, không phải yêu cầu của Lit.
- **[S2] Node.js — Packages:** https://nodejs.org/api/packages.html#package-entry-points — hợp đồng entry/exports.
- **[S3] webpack — Tree shaking:** https://webpack.js.org/guides/tree-shaking/ — side effects và CSS; cần fixture build cho bundler consumer thực tế, không suy diễn kết quả webpack thành kết quả Vite đã test.
- **[S4] Lit — React integration:** https://lit.dev/docs/frameworks/react/ — cầu nối property/event qua `@lit/react`; không giải quyết tự động mọi rich-content contract.
- **[S5] Vue — Web Components:** https://vuejs.org/guide/extras/web-components.html — `isCustomElement`, property binding và tích hợp custom element.
- **[S6] npm — npm pack:** https://docs.npmjs.com/cli/v11/commands/npm-pack/ — kiểm tra và tạo tarball, `dry-run`, chú ý lifecycle scripts.

Không dùng các trang này để khẳng định phiên bản dependency nào là mới nhất. Toolchain baseline được giữ nguyên trong đề xuất pilot.

### Modern Web Guidance

Đã tra `share custom elements` và đọc guide `web-components`, `custom-elements` bằng skill hiện có. Áp dụng ở mức kế hoạch:

- `web-components`: “wrap the real `<button>` rather than re-implementing it” — giữ native controls và behavior sẵn có khi đóng gói.
- `custom-elements`: “`connectedCallback` can run more than once.” và “Tear down in `disconnectedCallback`.” — đưa reconnect, cleanup, idempotent registration vào acceptance gate.

Các hướng dẫn này không phải bằng chứng rằng component đã vượt test mới; không đổi sang Shadow DOM vì quy chuẩn dự án yêu cầu Light DOM.
