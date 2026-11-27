// HEXUDON (Procon VN 2026) — bộ tối ưu cả trận cho chế độ 1 đội (players=1 => tất định).
//
// Build : clang++ -std=c++17 -O3 -march=native -pthread -o hexudon hexudon.cpp
// Chạy  :
//   ./hexudon kinds <problem.txt> [--day-ms 300] [--threads 12] [--maxref 2]
//        -> mô phỏng cả trận cho MỌI cấu hình xe tiếp tế (song song), xếp hạng theo luật thắng
//   ./hexudon solve <problem.txt> <out_plan.txt> [--kinds 0,1,0,0,0] [--day-ms 4000]
//        [--threads 12] [--horizon 2] [--seed 1] [--restarts 1]
//   ./hexudon check <problem.txt> <plan.txt>   -> mô phỏng chính xác 1 plan, in điểm
//
// Luật mô phỏng (đối chiếu với simulator đã khớp server chính thức):
//   - di chuyển: tốn stepCost(ô đang đứng) bước, đến ô mới khi xong; xăng trừ lúc HOÀN TẤT bước đi
//   - thứ tự mỗi step: trừ xăng -> di chuyển -> thu udon (theo số thứ tự xe) -> tiếp xăng (cùng ô) -> đếm traffic
//   - thu udon ở mọi frame t>=1 (kết thúc ngày trên spot => sáng hôm sau được +1)
//   - trạng thái đường: tổng "stay" 2 ngày trước so với busy*players / jammed*players

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <iostream>
#include <memory>
#include <mutex>
#include <numeric>
#include <queue>
#include <random>
#include <sstream>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>
using namespace std;

// ============================================================ bitset cỡ cố định (spot/loại)
// NW từ 64 bit: NW=1 -> tối đa 64 spot/loại (nhanh nhất), NW=4 -> 256. Biên dịch -DNW=4 cho bản đồ lớn.
#ifndef NW
#define NW 1
#endif
static const int MAXS = 64 * NW;
struct Mask {
    uint64_t w[NW];
    Mask() { for (int k = 0; k < NW; k++) w[k] = 0; }
    static Mask bit(int i) { Mask m; m.w[i >> 6] = 1ULL << (i & 63); return m; }
    bool test(int i) const { return w[i >> 6] >> (i & 63) & 1; }
    void set(int i) { w[i >> 6] |= 1ULL << (i & 63); }
    Mask& operator|=(const Mask& o) { for (int k = 0; k < NW; k++) w[k] |= o.w[k]; return *this; }
    Mask operator|(const Mask& o) const { Mask r; for (int k = 0; k < NW; k++) r.w[k] = w[k] | o.w[k]; return r; }
    Mask operator&(const Mask& o) const { Mask r; for (int k = 0; k < NW; k++) r.w[k] = w[k] & o.w[k]; return r; }
    Mask operator~() const { Mask r; for (int k = 0; k < NW; k++) r.w[k] = ~w[k]; return r; }
    bool operator==(const Mask& o) const { for (int k = 0; k < NW; k++) if (w[k] != o.w[k]) return false; return true; }
    bool any() const { for (int k = 0; k < NW; k++) if (w[k]) return true; return false; }
    int count() const { int c = 0; for (int k = 0; k < NW; k++) c += __builtin_popcountll(w[k]); return c; }
    template <class F> void each(F f) const {
        for (int k = 0; k < NW; k++) { uint64_t v = w[k]; while (v) { f(k * 64 + __builtin_ctzll(v)); v &= v - 1; } }
    }
    uint64_t hash() const { uint64_t h = 1469598103934665603ULL; for (int k = 0; k < NW; k++) h = (h ^ w[k]) * 1099511628211ULL; return h; }
};
static const int MAXROUTE = 120;  // số điểm tối đa trong lộ trình một xe tuần tra

// ============================================================ problem
static int H, W, NC, NS, NA, FUEL, D, PLAYERS, BUSY, JAM, NBR;
static vector<int> cellT, spotPos, spotBrand, spotStock, spotAt, agentStart, daySteps, daySecs;
static vector<int> brandIds;  // id loại gốc theo chỉ số nội bộ
static int SEL_LIMIT = 30;
static vector<array<int, 6>> nbr;
static vector<Mask> spotBrandBit;
static vector<int> OTHER;  // ước lượng số lượt đứng trên ô đường mỗi ngày của các đội khác (rỗng = 0)
static const int DY[6] = {-1, -1, 0, 1, 1, 0};
static const int DXE[6] = {0, 1, 1, 1, 0, -1};
static const int DXO[6] = {-1, 0, 1, 0, -1, -1};
enum { PLAIN = 0, ROAD = 1, MOUNT = 2, POND = 3 };

static inline int stepCost(int p, const vector<uint8_t>& st) {
    int c = cellT[p];
    if (c == PLAIN) return 2;
    if (c == MOUNT) return 3;
    static const int rc[3] = {1, 2, 4};
    return rc[st[p]];
}
static inline int fuelCost(int p) { return cellT[p] == PLAIN ? 1 : 2; }

static void readProblem(const char* path) {
    ifstream in(path);
    if (!in) { fprintf(stderr, "cannot open %s\n", path); exit(1); }
    in >> H >> W;
    NC = H * W;
    cellT.resize(NC);
    for (int i = 0; i < NC; i++) in >> cellT[i];
    in >> NS;
    spotPos.resize(NS); spotBrand.resize(NS); spotStock.resize(NS);
    vector<int> brands;
    for (int i = 0; i < NS; i++) { in >> spotPos[i] >> spotBrand[i] >> spotStock[i]; brands.push_back(spotBrand[i]); }
    sort(brands.begin(), brands.end());
    brands.erase(unique(brands.begin(), brands.end()), brands.end());
    NBR = brands.size();
    brandIds = brands;
    for (int i = 0; i < NS; i++) spotBrand[i] = lower_bound(brands.begin(), brands.end(), spotBrand[i]) - brands.begin();
    if (NS > MAXS || NBR > MAXS) { fprintf(stderr, "NS/NBR > %d: cần bản build -DNW=%d\n", MAXS, (max(NS, NBR) + 63) / 64); exit(5); }
    in >> NA;
    agentStart.resize(NA);
    for (int i = 0; i < NA; i++) in >> agentStart[i];
    in >> FUEL >> D;
    daySteps.resize(D);
    for (int i = 0; i < D; i++) in >> daySteps[i];
    in >> PLAYERS >> BUSY >> JAM;
    daySecs.assign(D, 30);
    { int x; for (int i = 0; i < D && (in >> x); i++) daySecs[i] = x; if (in >> x) SEL_LIMIT = x; }
    spotAt.assign(NC, -1);
    for (int i = 0; i < NS; i++) spotAt[spotPos[i]] = i;
    spotBrandBit.resize(NS);
    for (int i = 0; i < NS; i++) spotBrandBit[i] = Mask::bit(spotBrand[i]);
    nbr.resize(NC);
    for (int p = 0; p < NC; p++) {
        int y = p / W, x = p % W;
        for (int d = 0; d < 6; d++) {
            int ny = y + DY[d], nx = x + (y % 2 == 0 ? DXE[d] : DXO[d]);
            int q = (ny < 0 || ny >= H || nx < 0 || nx >= W) ? -1 : ny * W + nx;
            if (q >= 0 && cellT[q] == POND) q = -1;
            nbr[p][d] = q;
        }
    }
}
static inline Mask brandsOf(const Mask& spots) {
    Mask b;
    spots.each([&](int s) { b |= spotBrandBit[s]; });
    return b;
}

// ============================================================ exact simulator
struct AState { int kind, pos, fuel; };
struct SimOut {
    bool ok = false; string err;
    vector<AState> end; vector<int> stay;
    Mask brandMask; int servings = 0;
};
static SimOut simDay(const vector<AState>& start, const vector<vector<int>>& plan, const vector<uint8_t>& st, int S) {
    SimOut o;
    int n = start.size();
    if ((int)plan.size() != n) { o.err = "plan size"; return o; }
    for (int i = 0; i < n; i++) {
        int cur = start[i].pos, tot = 0;
        if (plan[i].empty()) { o.err = "agent " + to_string(i) + " empty"; return o; }
        for (int a : plan[i]) {
            if (a > 5) { o.err = "bad cmd"; return o; }
            if (a < 0) tot += -a;
            else {
                int nx = nbr[cur][a];
                if (nx < 0) { o.err = "agent " + to_string(i) + " move into pond/outside"; return o; }
                tot += stepCost(cur, st);
                cur = nx;
            }
        }
        if (tot != S) { o.err = "agent " + to_string(i) + " steps " + to_string(tot) + " != " + to_string(S); return o; }
    }
    vector<AState> a = start;
    vector<int> ptr(n, 0), doneAt(n, -1), target(n, -1), fc(n, 0);
    vector<int> stock = spotStock;
    vector<Mask> got(n);
    o.stay.assign(NC, 0);
    auto startAction = [&](int i, int t) {
        if (ptr[i] >= (int)plan[i].size()) { doneAt[i] = -1; target[i] = -1; return; }
        int x = plan[i][ptr[i]++];
        if (x < 0) { doneAt[i] = t - x; target[i] = -1; }
        else { target[i] = nbr[a[i].pos][x]; fc[i] = fuelCost(a[i].pos); doneAt[i] = t + stepCost(a[i].pos, st); }
    };
    for (int i = 0; i < n; i++) startAction(i, 0);
    for (int t = 1; t <= S; t++) {
        for (int i = 0; i < n; i++)
            if (doneAt[i] == t && target[i] >= 0 && a[i].kind == 0) {
                if (a[i].fuel < fc[i]) { o.err = "agent " + to_string(i) + " out of fuel at step " + to_string(t); return o; }
                a[i].fuel -= fc[i];
            }
        for (int i = 0; i < n; i++) if (doneAt[i] == t && target[i] >= 0) a[i].pos = target[i];
        for (int i = 0; i < n; i++) {
            int s = spotAt[a[i].pos];
            if (a[i].kind == 0 && s >= 0 && !got[i].test(s) && stock[s] > 0) {
                got[i].set(s); stock[s]--; o.servings++; o.brandMask |= spotBrandBit[s];
            }
        }
        for (int i = 0; i < n; i++)
            if (a[i].kind == 0)
                for (int j = 0; j < n; j++)
                    if (a[j].kind == 1 && a[j].pos == a[i].pos) { a[i].fuel = FUEL; break; }
        for (int i = 0; i < n; i++) if (cellT[a[i].pos] == ROAD) o.stay[a[i].pos]++;
        if (t < S) for (int i = 0; i < n; i++) if (doneAt[i] == t) startAction(i, t);
    }
    o.ok = true; o.end = a;
    return o;
}
static vector<uint8_t> statusFrom(const vector<int>* s1, const vector<int>* s2) {
    vector<uint8_t> st(NC, 0);
    bool oth = !OTHER.empty();
    for (int p = 0; p < NC; p++) {
        if (cellT[p] != ROAD) continue;
        int v = (s1 ? (*s1)[p] + (oth ? OTHER[p] : 0) : 0) + (s2 ? (*s2)[p] + (oth ? OTHER[p] : 0) : 0);
        st[p] = v < BUSY * PLAYERS ? 0 : v < JAM * PLAYERS ? 1 : 2;
    }
    return st;
}

// ============================================================ routing tables
struct SrcTab { vector<uint16_t> t, f; vector<int16_t> pred; };
static void dijkstra(int src, const vector<uint8_t>& st, int metric, SrcTab& o, const vector<uint8_t>* ban = nullptr, int pen = 0) {
    o.t.assign(NC, 65535); o.f.assign(NC, 65535); o.pred.assign(NC, -1);
    vector<int64_t> key(NC, INT64_MAX);
    vector<int> kp(NC, 0);
    priority_queue<pair<int64_t, int>, vector<pair<int64_t, int>>, greater<pair<int64_t, int>>> pq;
    key[src] = 0; o.t[src] = 0; o.f[src] = 0; pq.push({0, src});
    while (!pq.empty()) {
        auto [k, u] = pq.top(); pq.pop();
        if (k != key[u]) continue;
        int tu = o.t[u], fu = o.f[u], sc = stepCost(u, st), fcst = fuelCost(u);
        for (int d = 0; d < 6; d++) {
            int v = nbr[u][d];
            if (v < 0) continue;
            int tv = tu + sc, fv = fu + fcst;
            int pv = kp[u] + (ban ? (*ban)[u] : 0);  // phạt đi trên đường đã "đặt trước" cho ngày ngắn sắp tới
            // tie-break thứ 3: ưu tiên đi qua spot (spot = -1 trong khóa phụ)
            int64_t kv = metric == 0 ? ((int64_t)(tv + pv) * 8192 + fv) : ((int64_t)(fv + pv) * 8192 + tv);
            kv = kv * 4 + (spotAt[v] >= 0 ? 0 : 1);
            if (kv < key[v]) { key[v] = kv; o.t[v] = tv; o.f[v] = fv; o.pred[v] = u; kp[v] = pv; pq.push({kv, v}); }
        }
    }
}
static vector<int> nodeCell, cellNode, extraNodeCells;
static int K;
struct Tables {
    vector<uint8_t> st;
    vector<uint16_t> T[2], Fu[2];
    vector<Mask> M[2];
    vector<uint16_t> RS[2];  // số bước nằm trên ô đường dọc đường đi (tạo traffic)
    vector<SrcTab> src[2];
    inline int rs(int m, int a, int b) const { return RS[m][a * K + b]; }
    inline int t(int m, int a, int b) const { return T[m][a * K + b]; }
    inline int f(int m, int a, int b) const { return Fu[m][a * K + b]; }
    inline const Mask& mk(int m, int a, int b) const { return M[m][a * K + b]; }
};
static void buildTables(Tables& tb, const vector<uint8_t>& st, int threads, const vector<uint8_t>* ban = nullptr, int pen = 0) {
    if (ban && ban->empty()) ban = nullptr;
    tb.st = st;
    for (int m = 0; m < 2; m++) {
        tb.T[m].assign(K * K, 65535); tb.Fu[m].assign(K * K, 65535); tb.M[m].assign(K * K, Mask()); tb.RS[m].assign(K * K, 0);
        tb.src[m].assign(K, SrcTab());
    }
    atomic<int> next(0);
    auto work = [&]() {
        for (;;) {
            int job = next++;
            if (job >= 2 * K) break;
            int m = job / K, i = job % K;
            dijkstra(nodeCell[i], st, m, tb.src[m][i], ban, pen);
            const SrcTab& s = tb.src[m][i];
            for (int j = 0; j < K; j++) {
                int c = nodeCell[j];
                tb.T[m][i * K + j] = s.t[c];
                tb.Fu[m][i * K + j] = s.f[c];
                Mask mk; int rsum = 0;
                for (int x = c; x != nodeCell[i] && x >= 0; x = s.pred[x]) {
                    if (spotAt[x] >= 0) mk.set(spotAt[x]);
                    if (x != c && cellT[x] == ROAD) rsum += stepCost(x, st);
                }
                tb.M[m][i * K + j] = mk;
                tb.RS[m][i * K + j] = rsum;
            }
        }
    };
    vector<thread> th;
    for (int i = 0; i < max(1, threads); i++) th.emplace_back(work);
    for (auto& x : th) x.join();
}
static void pickNodes() {
    // spots trước (node i = spot i), rồi vị trí xuất phát, rồi các ô "trung tâm" làm điểm hẹn
    nodeCell.clear(); cellNode.assign(NC, -1);
    auto add = [&](int c) { if (cellNode[c] < 0) { cellNode[c] = nodeCell.size(); nodeCell.push_back(c); } };
    for (int i = 0; i < NS; i++) add(spotPos[i]);
    for (int i = 0; i < NA; i++) add(agentStart[i]);
    vector<uint8_t> smooth(NC, 0);
    vector<vector<uint16_t>> ds(NS);
    for (int s = 0; s < NS; s++) { SrcTab o; dijkstra(spotPos[s], smooth, 0, o); ds[s] = o.t; }
    vector<pair<int, int>> sc;
    for (int c = 0; c < NC; c++) {
        if (cellT[c] == POND || cellT[c] == ROAD || spotAt[c] >= 0) continue;
        vector<int> v(NS);
        for (int s = 0; s < NS; s++) v[s] = ds[s][c];
        sort(v.begin(), v.end());
        int k = min(NS, 5), tot = 0;
        for (int i = 0; i < k; i++) tot += v[i];
        sc.push_back({tot + (cellT[c] == MOUNT ? 3 : 0), c});
    }
    sort(sc.begin(), sc.end());
    vector<int> chosen;
    auto hexd = [&](int a, int b) {  // khoảng cách lục giác (offset -> cube)
        auto cube = [&](int p, int& x, int& y, int& z) { int r = p / W, q = p % W; x = q - (r - (r & 1)) / 2; z = r; y = -x - z; };
        int ax, ay, az, bx, by, bz; cube(a, ax, ay, az); cube(b, bx, by, bz);
        // dòng chẵn lệch phải: chuyển "even-r"
        auto cubeE = [&](int p, int& x, int& y, int& z) { int r = p / W, q = p % W; x = q - (r + (r & 1)) / 2; z = r; y = -x - z; };
        cubeE(a, ax, ay, az); cubeE(b, bx, by, bz);
        return max({abs(ax - bx), abs(ay - by), abs(az - bz)});
    };
    for (auto& [s, c] : sc) {
        if ((int)chosen.size() >= 16) break;
        bool ok = true;
        for (int x : chosen) if (hexd(x, c) < 4) { ok = false; break; }
        if (ok) chosen.push_back(c);
    }
    for (int c : chosen) add(c);
    for (int c : extraNodeCells) if (c >= 0 && c < NC && cellT[c] != POND) add(c);  // vị trí xe hiện tại (chế độ day), thêm cuối để chỉ số cũ không đổi
    K = nodeCell.size();
}

// ============================================================ plan model
static const int MAXR = 8, MAXST = 6;
struct Stop { int16_t node, leave; };
struct DayPlan { vector<vector<int16_t>> R; vector<vector<Stop>> Q; };
struct SV {  // vector cỡ cố định, sao chép không cấp phát bộ nhớ
    int16_t a[MAXR]; int n = 0;
    void push_back(int x) { a[n++] = (int16_t)x; }
    int size() const { return n; }
    int16_t& operator[](int i) { return a[i]; }
    const int16_t& operator[](int i) const { return a[i]; }
    int16_t* begin() { return a; } int16_t* end() { return a + n; }
    const int16_t* begin() const { return a; } const int16_t* end() const { return a + n; }
};
struct DayStart { SV pNode, pFuel, rNode; };
struct RefInfo {
    int nr = 0;
    int cnt[MAXR];
    int node[MAXR][MAXST], arr[MAXR][MAXST], lv[MAXR][MAXST];
    int endNode[MAXR];
    int road[MAXR];
};
struct Seg { int from, to, metric, wait; };  // wait: số bước chờ tại 'to' sau khi tới (điểm hẹn)
struct RouteRes { int endNode, endT, endF, reached, dead, road; Mask vis; };

static void computeRef(const DayPlan& P, const DayStart& s, const Tables& tb, int S, RefInfo& ri) {
    ri.nr = P.Q.size();
    for (int r = 0; r < ri.nr; r++) {
        int pos = s.rNode[r], t = 0, c = 0;
        ri.road[r] = 0;
        for (size_t k = 0; k < P.Q[r].size() && c < MAXST; k++) {
            int n = P.Q[r][k].node;
            int tt = t + tb.t(0, pos, n);
            if (tt > S) break;
            ri.road[r] += tb.rs(0, pos, n);
            int lv = max<int>(P.Q[r][k].leave, tt);
            if (lv > S) lv = S;
            ri.node[r][c] = n; ri.arr[r][c] = tt; ri.lv[r][c] = lv; c++;
            t = lv; pos = n;
        }
        if (c > 0) ri.lv[r][c - 1] = S;
        ri.cnt[r] = c;
        ri.endNode[r] = c ? ri.node[r][c - 1] : s.rNode[r];
    }
}

static int g_fuelAlloc = 0;  // --fuel-alloc
static RouteRes evalRoute(const vector<int16_t>& R, int start, int fuel, int S, const Tables& tb, const RefInfo& ri,
                          int endReserve, vector<Seg>* segs, int* arrT = nullptr, int* arrN = nullptr) {
    const int n = min<int>(R.size(), MAXROUTE + 4);
    int rep[MAXROUTE + 8], leg[MAXROUTE + 8], need[MAXROUTE + 8];
    int prev = start;
    for (int i = 0; i < n; i++) {
        int v = R[i];
        if (v >= 0) { rep[i] = v; leg[i] = tb.f(1, prev, v); }
        else {
            int r = -v - 1, best = 1 << 29, bc = prev;
            for (int k = 0; k < ri.cnt[r]; k++) { int x = tb.f(1, prev, ri.node[r][k]); if (x < best) { best = x; bc = ri.node[r][k]; } }
            rep[i] = bc; leg[i] = best >= (1 << 29) ? 0 : best;
        }
        prev = rep[i];
    }
    if (n > 0) need[n - 1] = R[n - 1] < 0 ? 0 : endReserve;
    for (int i = n - 2; i >= 0; i--) need[i] = (R[i + 1] < 0 ? 0 : need[i + 1]) + leg[i + 1];
    // --fuel-alloc: giữa hai lần tiếp xăng, chặng nào đi nhanh chọn theo thời gian tiết kiệm trên mỗi đơn vị xăng thêm
    // (tham lam theo tỉ lệ) thay vì nhanh từ đầu tới khi xăng chỉ còn đủ đi tiết kiệm.
    int8_t fast[MAXROUTE + 8];
    if (g_fuelAlloc) {
        int a = 0;
        while (a < n) {
            int b = a; while (b < n && R[b] >= 0) b++;  // [a, b) chặng spot, b = mốc tiếp xăng hoặc n
            int F0 = a == 0 ? fuel : FUEL;
            int E = 0; for (int i = a; i < min(b + 1, n); i++) E += leg[i];
            int slack = F0 - E - (b >= n ? endReserve : 0);
            struct L { double r; int i, df; } ls[MAXROUTE + 8]; int nl = 0;
            for (int i = a; i < b; i++) {
                int pv = i == 0 ? start : rep[i - 1];
                int ff = tb.f(0, pv, rep[i]), lf = tb.f(1, pv, rep[i]), ft = tb.t(0, pv, rep[i]), lt = tb.t(1, pv, rep[i]);
                int df = ff - lf, dt = lt - ft;
                fast[i] = 0;
                if (dt <= 0) continue;
                if (df <= 0) { fast[i] = 1; slack -= df; continue; }
                ls[nl++] = {(double)dt / df, i, df};
            }
            sort(ls, ls + nl, [](const L& x, const L& y) { return x.r > y.r; });
            for (int k = 0; k < nl; k++) if (ls[k].df <= slack) { fast[ls[k].i] = 1; slack -= ls[k].df; }
            a = b + 1;
        }
    }

    RouteRes o;
    int cur = start, t = 0, f = fuel;
    o.vis = spotAt[nodeCell[start]] >= 0 ? Mask::bit(spotAt[nodeCell[start]]) : Mask();
    o.reached = 0; o.dead = 0; o.road = 0;
    if (arrT) for (int i = 0; i < n; i++) arrT[i] = -1;
    for (int i = 0; i < n; i++) {
        int v = R[i];
        if (v >= 0) {
            int ft = tb.t(0, cur, v), ff = tb.f(0, cur, v), lt = tb.t(1, cur, v), lf = tb.f(1, cur, v);
            int m;
            if (g_fuelAlloc && !fast[i] && f >= lf) m = 1;
            else if (f - ff >= need[i]) m = 0;
            else if (f >= lf) m = 1;
            else { o.dead += n - i; break; }
            int tt = t + (m ? lt : ft);
            if (tt > S && m == 1 && f >= ff && t + ft <= S) { m = 0; tt = t + ft; }
            if (tt > S) { o.dead += n - i; break; }
            if (segs) segs->push_back({cur, v, m, 0});
            f -= m ? lf : ff;
            o.vis |= tb.mk(m, cur, v);
            o.road += tb.rs(m, cur, v);
            t = tt; cur = v; o.reached++;
            if (arrT) { arrT[i] = t; arrN[i] = v; }
        } else {
            int r = -v - 1, bestMM = 1 << 29, bk = -1, bm = 0, ba = 0;
            for (int k = 0; k < ri.cnt[r]; k++) {
                int c = ri.node[r][k], m;
                if (f >= tb.f(0, cur, c)) m = 0;
                else if (f >= tb.f(1, cur, c)) m = 1;
                else continue;
                int a = t + tb.t(m, cur, c);
                int mm = max({a, ri.arr[r][k], 1});
                if (mm > ri.lv[r][k] || mm > S) continue;
                if (mm < bestMM) { bestMM = mm; bk = k; bm = m; ba = a; }
            }
            if (bk < 0) { o.dead++; continue; }
            int c = ri.node[r][bk];
            if (segs) segs->push_back({cur, c, bm, bestMM - ba});
            o.vis |= tb.mk(bm, cur, c);
            o.road += tb.rs(bm, cur, c);
            t = bestMM; f = FUEL; cur = c; o.reached++;
            if (arrT) { arrT[i] = t; arrN[i] = c; }
        }
    }
    o.endNode = cur; o.endT = t; o.endF = f;
    return o;
}

// ============================================================ solver context
struct Weights {
    double brand = 1000, newBrand = 3000, serv = 1, spotEnd = 0.8, rescue = 120, fuelKeep = 0.004, dead = 0.02, time = 1e-4;
    double look = 0.85;  // trọng số các ngày nhìn trước
    int ruinPct = 7;
    int reopt = 0;        // số lần trên 10000 bước SA dựng lại cả lộ trình một xe (--reopt)
    int reoptIt = 1500;   // số vòng SA trong một lần dựng lại (--reopt-it); ILS: số vòng nhiễu = reoptIt/100
    int reoptMode = 0;    // 0 = SA, 1 = ILS (--reopt-mode)
    int rdv = 0, refpl = 0; // số lần trên 10000 bước SA: điểm hẹn tại spot (--rdv), đặt lại mốc tiếp xăng (--refpl)
    int segdp = 0;          // số lần trên 10000 bước SA giải đúng một đoạn lộ trình (--segdp)
    double brandRelax = 0;  // phần đầu SA có trọng số loại ngày nhỏ, tăng dần lên đủ (--brand-relax f)
    double brandLow = 2;    // trọng số loại ngày lúc đầu phần nới (--brand-low)
    double road = 0;        // phạt mỗi bước trên đường ở ngày đứng trước ngày ngắn
    double shortFrac = 0.85;// ngày "ngắn" = số bước < shortFrac * trung bình
    double cover = 0;  // phạt mỗi loại ước lượng không phủ được ngày sau horizon
    double nextServ = 0;  // thưởng mỗi spot ước lượng ghé được ngày sau horizon từ vị trí cuối (--w-next)
    int clonePct = 0;     // số phần (trên ~100) của bước nhân bản lộ trình, lấy từ phần swap (--clone)
    double fuelShort = 0; // phạt mỗi đơn vị xăng thiếu so với nhu cầu ngày sau horizon (--w-fuelshort, cần xe tiếp tế)
};
struct Ctx {
    int Hh;                       // số ngày trong horizon
    vector<int> S;                // steps từng ngày
    vector<const Tables*> tb;     // bảng cho từng ngày
    vector<int> reserveNum, reserveDen; // ngân sách xăng khi không có xe tiếp tế
    bool endIsMatchEnd;           // ngày cuối horizon = ngày cuối trận
    int nextS = 0;                // số bước của ngày ngay sau horizon
    vector<float> nextVal;        // [node]: số spot một xe ghé được trong nextS bước từ node (tham lam), rỗng = tắt
    Mask matchBrands;             // loại đã có trong trận trước hôm nay
    int NP, NR;
    vector<int> hubs;             // node có thể làm điểm hẹn
    vector<double> roadW;         // phạt mỗi bước nằm trên đường, theo ngày
    vector<double> fuelW;         // thưởng xăng cuối ngày (trước ngày ngắn cố định)
    vector<vector<int>> nearSpots;// spot gần nhau
    Weights w;
};
static thread_local double g_bscale = 1.0;  // hệ số trọng số loại trong ngày khi nới (--brand-relax)
struct DayVal { double val; int brands, serv, dead; Mask smask; DayStart end; int sumT; };

static DayVal evalDay(const Ctx& C, int h, const DayPlan& P, const DayStart& s, const Mask& prevBrands,
                      vector<vector<Seg>>* segs = nullptr, RefInfo* riOut = nullptr) {
    const Tables& tb = *C.tb[h];
    int S = C.S[h];
    RefInfo ri;
    computeRef(P, s, tb, S, ri);
    if (riOut) *riOut = ri;
    DayVal dv;
    dv.end = s;
    Mask uni;
    int cnt[MAXS] = {0};
    dv.dead = 0; dv.sumT = 0;
    int roadSum = 0;
    for (int p = 0; p < C.NP; p++) {
        int reserve = 0;
        if (C.NR == 0 && C.reserveDen[h] > 0) reserve = s.pFuel[p] - (int)((long long)s.pFuel[p] * C.reserveNum[h] / C.reserveDen[h]);
        RouteRes rr = evalRoute(P.R[p], s.pNode[p], s.pFuel[p], S, tb, ri, reserve, segs ? &(*segs)[p] : nullptr);
        uni |= rr.vis;
        rr.vis.each([&](int b) { cnt[b]++; });
        dv.end.pNode[p] = rr.endNode; dv.end.pFuel[p] = rr.endF;
        dv.dead += rr.dead; dv.sumT += rr.endT; roadSum += rr.road;
    }
    for (int r = 0; r < C.NR; r++) { dv.end.rNode[r] = ri.endNode[r]; roadSum += ri.road[r]; }
    double fuelBonus = 0;
    if (h < (int)C.fuelW.size() && C.fuelW[h] > 0) for (int p = 0; p < C.NP; p++) fuelBonus += C.fuelW[h] * dv.end.pFuel[p];
    int serv = 0;
    for (int b = 0; b < NS; b++) serv += min(cnt[b], spotStock[b]);
    Mask bm = brandsOf(uni);
    dv.brands = bm.count();
    dv.serv = serv;
    dv.smask = bm;
    int nb = (bm & ~prevBrands).count();
    dv.val = C.w.brand * g_bscale * dv.brands + C.w.newBrand * nb + C.w.serv * serv - C.w.dead * dv.dead - C.w.time * dv.sumT - C.roadW[h] * roadSum + fuelBonus;
    return dv;
}
// ước lượng số loại phủ được ngày kế tiếp: chèn rẻ nhất (theo thời gian) từ vị trí cuối ngày
static int coverEstimate(const Ctx& C, const DayStart& e, const Tables& tb, int S) {
    int NP = C.NP;
    static thread_local int route[MAXR][MAXROUTE + 8];
    int len[MAXR], tcur[MAXR];
    Mask covered;
    for (int p = 0; p < NP; p++) {
        route[p][0] = e.pNode[p]; len[p] = 1; tcur[p] = 0;
        int sp = spotAt[nodeCell[e.pNode[p]]];
        if (sp >= 0) covered.set(sp);
    }
    Mask coveredB = brandsOf(covered);
    for (;;) {
        int best = 1 << 29, bs = -1, bp = -1, bi = -1;
        for (int s = 0; s < NS; s++) {
            if (coveredB.test(spotBrand[s])) continue;
            for (int p = 0; p < NP; p++) {
                if (len[p] >= MAXROUTE) continue;
                for (int i = 1; i <= len[p]; i++) {
                    int a = route[p][i - 1];
                    int dlt = tb.t(0, a, s);
                    if (i < len[p]) { int b = route[p][i]; dlt += tb.t(0, s, b) - tb.t(0, a, b); }
                    if (tcur[p] + dlt <= S && dlt < best) { best = dlt; bs = s; bp = p; bi = i; }
                }
            }
        }
        if (bs < 0) break;
        for (int j = len[bp]; j > bi; j--) route[bp][j] = route[bp][j - 1];
        route[bp][bi] = bs; len[bp]++; tcur[bp] += best;
        coveredB |= spotBrandBit[bs];
    }
    return coveredB.count();
}
// --rescue-frac F: xe tuần tra chỉ cần đủ xăng đi F phần quãng đường tới ô cuối của xe tiếp tế (mặc định 1). Hôm sau
// xe tiếp tế (xăng vô hạn) cũng chạy tới gặp nên nhu cầu thật ~ nửa đường; phạt đủ quãng kéo xe về đổ đầy bình ở
// cuối ngày (chain Q03 t4: mình dồn 3 xe về xe tiếp tế cuối ngày ngắn, DAU 2 để xe ở xa với 57–81 xăng).
static double g_rescueFrac = 1.0;
static double g_fuelRate = 1.5;  // xăng trung bình mỗi bước trên bản đồ (tính khi đọc đề)
static double terminalVal(const Ctx& C, const DayStart& e, const Tables& tb, unordered_map<uint64_t, int>* memo = nullptr) {
    if (C.endIsMatchEnd) return 0;
    double v = 0;
    if (C.w.cover > 0 && C.nextS > 0) {
        uint64_t key = 1469598103934665603ULL;
        for (int p = 0; p < C.NP; p++) key = (key ^ (uint64_t)e.pNode[p]) * 1099511628211ULL;
        int est;
        auto it = memo ? memo->find(key) : memo->end();
        if (memo && it != memo->end()) est = it->second;
        else { est = coverEstimate(C, e, tb, C.nextS); if (memo && memo->size() < 200000) (*memo)[key] = est; }
        v -= C.w.cover * (NBR - est);
    }
    if (!C.nextVal.empty()) for (int p = 0; p < C.NP; p++) v += C.w.nextServ * C.nextVal[e.pNode[p]];
    for (int p = 0; p < C.NP; p++) {
        if (spotAt[nodeCell[e.pNode[p]]] >= 0) v += C.w.spotEnd;
        v += C.w.fuelKeep * e.pFuel[p];
        if (C.w.fuelShort > 0 && C.NR > 0 && C.nextS > 0) {
            // thiếu xăng cho cả ngày sau -> ngày đó phải vòng đi nạp (đắt nhất khi ngày sau ngắn)
            int need = min(FUEL, (int)(C.nextS * g_fuelRate + 0.5));
            if (e.pFuel[p] < need) v -= C.w.fuelShort * (need - e.pFuel[p]);
        }
        if (C.NR > 0) {
            int need = 1 << 29;
            for (int r = 0; r < C.NR; r++) need = min(need, tb.f(1, e.pNode[p], e.rNode[r]));
            if (g_rescueFrac != 1.0) need = (int)ceil(need * g_rescueFrac);
            if (e.pFuel[p] < need) v -= C.w.rescue;
        }
    }
    return v;
}

// ============================================================ beam orienteering từng xe (--opseed W)
// Kho đủ cho mọi xe (thường gặp) thì Q ngày = tổng số spot từng xe ghé: mỗi xe là một bài orienteering riêng, chỉ ràng
// nhau qua phủ loại. Beam theo độ sâu: trạng thái (node cuối, tập spot đã ghé, thời gian), mở rộng sang mọi spot chưa ghé
// còn kịp giờ, gộp trùng (cùng tập + node cuối) giữ thời gian nhỏ, giữ W trạng thái tốt nhất (nhiều spot, rồi ít thời gian).
// Bỏ qua xăng: SA sau đó thêm điểm hẹn tiếp xăng. Trả về <= keepN lộ trình khác tập, nhiều spot nhất.
static void opBeam(int start, int S, const Tables& tb, int W, int keepN, vector<vector<int16_t>>& outR, vector<Mask>& outV) {
    struct St { Mask vis; int16_t last, time, cnt; int par; };
    vector<St> all;
    Mask v0; int s0 = spotAt[nodeCell[start]]; if (s0 >= 0) v0.set(s0);
    all.push_back({v0, (int16_t)start, 0, (int16_t)v0.count(), -1});
    vector<int> layer = {0};
    unordered_map<uint64_t, int> seen;
    vector<St> cand;
    while (!layer.empty()) {
        cand.clear(); seen.clear();
        for (int id : layer) {
            St cs = all[id];
            for (int x = 0; x < NS; x++) {
                if (cs.vis.test(x)) continue;
                int t = cs.time + tb.t(0, cs.last, x);
                if (t > S) continue;
                Mask nv = cs.vis | tb.mk(0, cs.last, x); nv.set(x);
                uint64_t key = nv.hash() * 1315423911ULL + (uint64_t)x;
                St ns{nv, (int16_t)x, (int16_t)t, (int16_t)nv.count(), id};
                auto it = seen.find(key);
                if (it != seen.end()) { if (cand[it->second].time > t) cand[it->second] = ns; continue; }
                seen[key] = cand.size(); cand.push_back(ns);
            }
        }
        if ((int)cand.size() > W) {
            // xếp theo thời gian trừ lambda * số spot (lambda ~ số bước trung bình cho một spot): giữ trạng thái còn nhiều giờ
            static double lam = getenv("OPLAMBDA") ? atof(getenv("OPLAMBDA")) : 6.0;
            nth_element(cand.begin(), cand.begin() + W, cand.end(), [](const St& a, const St& b) { return a.time - lam * a.cnt < b.time - lam * b.cnt; });
            cand.resize(W);
        }
        layer.clear();
        for (auto& c : cand) { layer.push_back(all.size()); all.push_back(c); }
    }
    vector<int> idx(all.size());
    for (size_t i = 0; i < all.size(); i++) idx[i] = i;
    sort(idx.begin(), idx.end(), [&](int a, int b) { return all[a].cnt != all[b].cnt ? all[a].cnt > all[b].cnt : all[a].time < all[b].time; });
    vector<uint64_t> got;
    outR.clear(); outV.clear();
    for (int id : idx) {
        if ((int)outR.size() >= keepN) break;
        uint64_t hv = all[id].vis.hash();
        if (find(got.begin(), got.end(), hv) != got.end()) continue;
        got.push_back(hv);
        vector<int16_t> r;
        for (int k = id; k > 0; k = all[k].par) r.push_back(all[k].last);
        reverse(r.begin(), r.end());
        outR.push_back(r); outV.push_back(all[id].vis);
    }
}
static atomic<long long> g_iters(0);
static atomic<int> g_recomb(0);  // số lần --recomb cải thiện bản tốt nhất
static atomic<long long> g_rd[8];  // thống kê --reopt: lần cho, lần nhận đủ, tổng spot trước, sau, số lần sau>trước, lần đủ loại
// hạn chót cứng toàn chương trình (pick): trận đang mô phỏng dừng ở đầu ngày kế tiếp khi quá hạn
static chrono::steady_clock::time_point g_deadline;
static bool g_hasDeadline = false;
static bool pastDeadline() { return g_hasDeadline && chrono::steady_clock::now() > g_deadline; }
struct Search {
    const Ctx& C;
    DayStart s0;
    vector<DayPlan> plan;
    vector<DayVal> cache;  // cache[h] = kết quả ngày h
    DayPlan savedPlan; DayVal savedCache[8];
    unordered_map<uint64_t, int> memo;
    double total = 0;
    mt19937_64 rng;
    Search(const Ctx& c, const DayStart& s, uint64_t seed) : C(c), s0(s), rng(seed) {}
    inline int rnd(int n) { return (int)(rng() % (uint64_t)n); }
    inline double urand() { return (rng() >> 11) * (1.0 / 9007199254740992.0); }

    double evalFrom(int h0) {
        double v = 0;
        for (int h = 0; h < h0; h++) v += (h ? C.w.look : 1.0) * cache[h].val;
        for (int h = h0; h < C.Hh; h++) {
            const DayStart& st = h ? cache[h - 1].end : s0;
            Mask prevB = C.matchBrands;
            for (int k = 0; k < h; k++) prevB |= cache[k].smask;
            cache[h] = evalDay(C, h, plan[h], st, prevB);
            v += (h ? C.w.look : 1.0) * cache[h].val;
        }
        v += terminalVal(C, cache[C.Hh - 1].end, *C.tb[C.Hh - 1], &memo);
        return v;
    }
    double evalAll() { cache.resize(C.Hh); return total = evalFrom(0); }

    // ---------- tham lam: chèn spot để phủ loại trước, rồi tăng phần ăn
    void greedyRepair(int h, double noise) {
        const Tables& tb = *C.tb[h];
        for (int iter = 0; iter < 200; iter++) {
            DayStart st = h ? cache[h - 1].end : s0;
            RefInfo ri;
            computeRef(plan[h], st, tb, C.S[h], ri);
            vector<RouteRes> base(C.NP);
            Mask uni;
            int cnt[MAXS] = {0};
            for (int p = 0; p < C.NP; p++) {
                base[p] = evalRoute(plan[h].R[p], st.pNode[p], st.pFuel[p], C.S[h], tb, ri, 0, nullptr);
                uni |= base[p].vis;
                base[p].vis.each([&](int b) { cnt[b]++; });
            }
            Mask bm = brandsOf(uni);
            // 1) ước lượng nhanh bằng tra bảng cho mọi (spot, xe, vị trí); 2) mô phỏng đầy đủ vài ứng viên tốt nhất
            struct Cand { double sc; int p, i, s; };
            static thread_local vector<Cand>* candsP = nullptr; if (!candsP) candsP = new vector<Cand>(); auto& cands = *candsP;  // MinGW: thread_local có destructor làm hỏng heap
            cands.clear();
            for (int p = 0; p < C.NP; p++) {
                auto& R = plan[h].R[p];
                if (R.size() >= MAXROUTE) continue;
                int n = R.size();
                int cell[MAXROUTE + 4];  // node đại diện của từng phần tử
                for (int i = 0; i < n; i++) cell[i] = R[i] >= 0 ? R[i] : (ri.cnt[-R[i] - 1] ? ri.node[-R[i] - 1][0] : st.pNode[p]);
                int slack = C.S[h] - base[p].endT;
                for (int sp = 0; sp < NS; sp++) {
                    if (base[p].vis.test(sp)) continue;
                    bool newBrand = !bm.test(spotBrand[sp]);
                    if (cnt[sp] >= spotStock[sp] && !newBrand) continue;
                    for (int i = 0; i <= n; i++) {
                        int a2 = i ? cell[i - 1] : st.pNode[p];
                        int dt = tb.t(0, a2, sp);
                        if (i < n) dt += tb.t(0, sp, cell[i]) - tb.t(0, a2, cell[i]);
                        if (i >= base[p].reached + 1 && i < n) continue;  // sau điểm đã bị cắt
                        if (dt > slack + 4) continue;
                        double sc = (newBrand ? 1000.0 : 0.0) + 10.0 - dt + noise * urand() * 6;
                        cands.push_back({sc, p, i, sp});
                    }
                }
            }
            int bp = -1, bi = -1, bs = -1;
            if (!cands.empty()) {
                int top = min<int>(cands.size(), 12);
                partial_sort(cands.begin(), cands.begin() + top, cands.end(), [](const Cand& x, const Cand& y) { return x.sc > y.sc; });
                double bestScore = -1e18;
                for (int k = 0; k < top; k++) {
                    auto [sc0, p, i, sp] = cands[k];
                    auto& R = plan[h].R[p];
                    R.insert(R.begin() + i, (int16_t)sp);
                    RouteRes rr = evalRoute(R, st.pNode[p], st.pFuel[p], C.S[h], tb, ri, 0, nullptr);
                    R.erase(R.begin() + i);
                    if (!rr.vis.test(sp) || rr.dead > base[p].dead) continue;
                    if ((base[p].vis & ~rr.vis).any()) continue;
                    Mask gained = rr.vis & ~base[p].vis;
                    int gainB = (brandsOf(gained) & ~bm).count();
                    int gainS = gained.count();
                    int dt = rr.endT - base[p].endT;
                    int df = base[p].endF - rr.endF;
                    double sc = gainB * 1000.0 + gainS * 10.0 - dt - 0.15 * df + noise * urand() * 6;
                    if (sc > bestScore) { bestScore = sc; bp = p; bi = i; bs = sp; }
                }
            }
            if (bp < 0) break;
            plan[h].R[bp].insert(plan[h].R[bp].begin() + bi, (int16_t)bs);
            // cập nhật cache ngày h để vòng sau dùng điểm xuất phát đúng của ngày sau (chỉ cần h)
        }
    }
    static DayPlan reversedOf(const DayPlan& prev, const DayStart& prevStart, int NP, int NR, const DayStart& st, int S) {
        DayPlan P;
        P.R.assign(NP, {});
        P.Q.assign(NR, {});
        for (int p = 0; p < NP; p++) {
            for (int i = (int)prev.R[p].size() - 1; i >= 0; i--) if (prev.R[p][i] >= 0) P.R[p].push_back(prev.R[p][i]);
            int s0 = prevStart.pNode[p];
            if (s0 < NS) {
                bool has = false;
                for (int v : P.R[p]) if (v == s0) has = true;
                if (!has) P.R[p].push_back(s0);
            }
        }
        for (int r = 0; r < NR; r++) P.Q[r].push_back({st.rNode[r], (int16_t)S});
        return P;
    }
    void initDayReverse(int h) {
        const DayStart& ps = h >= 2 ? cache[h - 2].end : s0;
        plan[h] = reversedOf(plan[h - 1], ps, C.NP, C.NR, cache[h - 1].end, C.S[h]);
        evalFrom(h);
        greedyRepair(h, 0.0);
    }
    void initDay(int h) {
        DayPlan P;
        P.R.assign(C.NP, {});
        P.Q.assign(C.NR, {});
        const DayStart& st = h ? cache[h - 1].end : s0;
        for (int r = 0; r < C.NR; r++) P.Q[r].push_back({st.rNode[r], (int16_t)C.S[h]});
        plan[h] = P;
        greedyRepair(h, 0.0);
    }

    // ---------- các bước lân cận
    int pickNodeForStop(int h) {
        int x = rnd(10);
        if (x < 4) {  // node trong lộ trình của một xe tuần tra
            int p = rnd(C.NP);
            auto& R = plan[h].R[p];
            vector<int> c;
            for (int v : R) if (v >= 0) c.push_back(v);
            if (!c.empty()) return c[rnd(c.size())];
        }
        if (x < 6) {  // vị trí đầu ngày của một xe tuần tra
            const DayStart& st = h ? cache[h - 1].end : s0;
            return st.pNode[rnd(C.NP)];
        }
        if (x < 8) return rnd(NS);
        return C.hubs[rnd(C.hubs.size())];
    }
    // ---------- dựng lại lộ trình một xe (--reopt): SA chỉ trên lộ trình xe p, các xe khác giữ nguyên.
    // Giá trị: 1000 * số loại trong needB xe p phủ + số spot còn kho sau các xe khác. needB = loại không xe nào khác phủ,
    // có thể thêm một loại đang do đúng một xe khác phủ (chuyển trách nhiệm); khi đó xe kia được dựng lại không cần loại đó.
    // SA chung không làm được việc này vì bước trung gian mất loại (-1000).
    int reserveOf(int h, const DayStart& st, int p) const {
        return (C.NR == 0 && C.reserveDen[h] > 0) ? st.pFuel[p] - (int)((long long)st.pFuel[p] * C.reserveNum[h] / C.reserveDen[h]) : 0;
    }
    double routeVal(const vector<int16_t>& R, int p, const DayStart& st, int S, const Tables& tb, const RefInfo& ri, int reserve,
                    const Mask& needB, const int* cntO) {
        RouteRes rr = evalRoute(R, st.pNode[p], st.pFuel[p], S, tb, ri, reserve, nullptr);
        int g = 0;
        rr.vis.each([&](int s) { if (cntO[s] < spotStock[s]) g++; });
        return 1000.0 * (brandsOf(rr.vis) & needB).count() + g - 0.02 * rr.dead - 1e-3 * rr.endT + 2e-4 * rr.endF;
    }
    // ILS cho orienteering một xe: (1) 2-opt / or-opt nhận nếu giá trị tăng (thời gian giảm là tăng nhỏ),
    // (2) chèn tốt nhất mọi spot chưa có ở mọi vị trí tới khi hết cải thiện, (3) nhiễu: bỏ 1-4 spot (ngẫu nhiên hoặc một đoạn).
    void reoptILS(int h, int p, const Mask& needB, const int* cntO, const DayStart& st, const RefInfo& ri) {
        const Tables& tb = *C.tb[h];
        int S = C.S[h], reserve = reserveOf(h, st, p);
        auto val = [&](const vector<int16_t>& R) { return routeVal(R, p, st, S, tb, ri, reserve, needB, cntO); };
        vector<int16_t> R = plan[h].R[p], best = R, T;
        // bỏ phần đuôi chết để danh sách gọn
        double cur = val(R), bv = cur;
        int rounds = max(1, C.w.reoptIt / 100);
        for (int round = 0; round < rounds; round++) {
            bool imp = true;
            while (imp) {
                imp = false;
                int n = R.size();
                for (int i = 0; i + 1 < n && !imp; i++)  // 2-opt
                    for (int j = i + 1; j < n; j++) {
                        T = R; reverse(T.begin() + i, T.begin() + j + 1);
                        double v = val(T);
                        if (v > cur + 1e-9) { R.swap(T); cur = v; imp = true; break; }
                    }
                for (int len = 1; len <= 3 && !imp; len++)  // or-opt
                    for (int i = 0; i + len <= n && !imp; i++)
                        for (int j = 0; j <= n - len; j++) {
                            if (j == i) continue;
                            T = R;
                            vector<int16_t> blk(T.begin() + i, T.begin() + i + len);
                            T.erase(T.begin() + i, T.begin() + i + len);
                            T.insert(T.begin() + j, blk.begin(), blk.end());
                            double v = val(T);
                            if (v > cur + 1e-9) { R.swap(T); cur = v; imp = true; break; }
                        }
                if (!imp && (int)R.size() < MAXROUTE) {  // chèn tốt nhất
                    bool in[MAXS] = {false};
                    for (int v : R) if (v >= 0 && v < NS) in[v] = true;
                    double bvv = cur + 1e-9; int bs = -1, bi = -1;
                    for (int sp = 0; sp < NS; sp++) {
                        if (in[sp]) continue;
                        for (int i = 0; i <= n; i++) {
                            T = R; T.insert(T.begin() + i, (int16_t)sp);
                            double v = val(T);
                            if (v > bvv) { bvv = v; bs = sp; bi = i; }
                        }
                    }
                    if (bs >= 0) { R.insert(R.begin() + bi, (int16_t)bs); cur = bvv; imp = true; }
                }
                if (!imp) {  // bỏ spot không đóng góp (chết hoặc trùng)
                    for (int i = 0; i < (int)R.size(); i++) {
                        if (R[i] < 0) continue;
                        T = R; T.erase(T.begin() + i);
                        double v = val(T);
                        if (v >= cur - 1e-12 && v > cur - 1e-3 && v != cur) { if (v > cur) { R.swap(T); cur = v; imp = true; break; } }
                    }
                }
            }
            if (cur > bv + 1e-9) { bv = cur; best = R; }
            else if (cur < bv - 1e-9 && rnd(4) == 0) { R = best; cur = bv; }  // thỉnh thoảng quay về tốt nhất
            // nhiễu
            int n = R.size();
            if (n == 0) continue;
            if (rnd(2)) {
                int k = 1 + rnd(4);
                for (int t = 0; t < k && !R.empty(); t++) { int i = rnd(R.size()); if (R[i] >= 0) R.erase(R.begin() + i); }
            } else {
                int len = 1 + rnd(min(4, n)), i = rnd(n - len + 1);
                vector<int16_t> keep;
                for (int k = 0; k < n; k++) if (k < i || k >= i + len || R[k] < 0) keep.push_back(R[k]);
                R = keep;
            }
            cur = val(R);
        }
        plan[h].R[p] = best;
    }
    void reoptRoute(int h, int p, const Mask& needB, const int* cntO, const DayStart& st, const RefInfo& ri) {
        if (C.w.reoptMode == 1) { reoptILS(h, p, needB, cntO, st, ri); return; }
        const Tables& tb = *C.tb[h];
        int S = C.S[h], reserve = reserveOf(h, st, p), iters = C.w.reoptIt;
        vector<int16_t> R = plan[h].R[p], best = R, Rn;
        double cur = routeVal(R, p, st, S, tb, ri, reserve, needB, cntO), bv = cur;
        for (int it = 0; it < iters; it++) {
            double T = 1.5 * pow(0.02 / 1.5, (double)it / iters);
            Rn = R;
            int n = Rn.size(), mv = rnd(6);
            if (mv == 0) {  // chèn spot chưa có
                if (n >= MAXROUTE) continue;
                int s;
                if (n && rnd(2)) { int v = Rn[rnd(n)]; s = v >= 0 && v < NS ? C.nearSpots[v][rnd(min<int>(6, C.nearSpots[v].size()))] : rnd(NS); }
                else s = rnd(NS);
                bool has = false; for (int v : Rn) if (v == s) has = true;
                if (has) continue;
                Rn.insert(Rn.begin() + rnd(n + 1), (int16_t)s);
            } else if (mv == 1) {  // xoá một spot (giữ điểm hẹn tiếp xăng)
                if (!n) continue;
                int i = rnd(n); if (Rn[i] < 0) continue;
                Rn.erase(Rn.begin() + i);
            } else if (mv == 2) {  // 2-opt
                if (n < 2) continue;
                int i = rnd(n), j = rnd(n); if (i > j) swap(i, j); if (i == j) continue;
                reverse(Rn.begin() + i, Rn.begin() + j + 1);
            } else if (mv == 3) {  // or-opt
                if (n < 2) continue;
                int len = 1 + rnd(3); if (len > n) len = n;
                int i = rnd(n - len + 1);
                vector<int16_t> blk(Rn.begin() + i, Rn.begin() + i + len);
                Rn.erase(Rn.begin() + i, Rn.begin() + i + len);
                if (rnd(2)) reverse(blk.begin(), blk.end());
                Rn.insert(Rn.begin() + rnd(Rn.size() + 1), blk.begin(), blk.end());
            } else if (mv == 4) {  // thay bằng spot gần chưa có
                if (!n) continue;
                int i = rnd(n); if (Rn[i] < 0 || Rn[i] >= NS) continue;
                int s = C.nearSpots[Rn[i]][rnd(min<int>(8, C.nearSpots[Rn[i]].size()))];
                bool has = false; for (int v : Rn) if (v == s) has = true;
                if (has) continue;
                Rn[i] = (int16_t)s;
            } else {  // đổi chỗ hai phần tử
                if (n < 2) continue;
                swap(Rn[rnd(n)], Rn[rnd(n)]);
            }
            double v = routeVal(Rn, p, st, S, tb, ri, reserve, needB, cntO);
            if (v >= cur || urand() < exp((v - cur) / T)) {
                R.swap(Rn); cur = v;
                if (v > bv) { bv = v; best = R; }
            }
        }
        plan[h].R[p] = best;
    }
    bool reoptCar(int h) {
        const Tables& tb = *C.tb[h];
        int S = C.S[h], NP = C.NP;
        const DayStart& st = h ? cache[h - 1].end : s0;
        RefInfo ri;
        computeRef(plan[h], st, tb, S, ri);
        Mask vis[MAXR], allB;
        static atomic<int> tested(0);
        if (getenv("REOPT_TEST") && tested++ == 0) {
            int z[MAXS] = {0};
            for (int it : {1500, 6000, 30000}) {
                Weights& w = const_cast<Weights&>(C.w); int keep = w.reoptIt; w.reoptIt = it;
                fprintf(stderr, "reopt-test it %d:", it);
                for (int p = 0; p < C.NP; p++) {
                    auto saved = plan[h].R[p];
                    for (int rep = 0; rep < 3; rep++) {
                        plan[h].R[p].clear();
                        for (int v : saved) if (v < 0) plan[h].R[p].push_back(v);
                        reoptRoute(h, p, Mask(), z, st, ri);
                        fprintf(stderr, " %d", evalRoute(plan[h].R[p], st.pNode[p], st.pFuel[p], S, tb, ri, 0, nullptr).vis.count());
                    }
                    fprintf(stderr, " |");
                    plan[h].R[p] = saved;
                }
                fprintf(stderr, "\n");
                w.reoptIt = keep;
            }
        }
        for (int s = 0; s < NS; s++) allB |= spotBrandBit[s];
        for (int q = 0; q < NP; q++) vis[q] = evalRoute(plan[h].R[q], st.pNode[q], st.pFuel[q], S, tb, ri, reserveOf(h, st, q), nullptr).vis;
        auto others = [&](int p, Mask& spots, int* cnt) {
            spots = Mask();
            for (int s = 0; s < NS; s++) cnt[s] = 0;
            for (int q = 0; q < NP; q++) if (q != p) { spots |= vis[q]; vis[q].each([&](int s) { cnt[s]++; }); }
        };
        int cntO[MAXS];
        Mask oS;
        if (NP > 1 && rnd(3)) {  // xe q cho đi mọi loại chỉ nó phủ: mỗi loại sang xe gần nhất (có nhiễu), dựng lại các xe nhận rồi xe q
            int bc[MAXS] = {0}, owner[MAXS];
            for (int r = 0; r < NP; r++) brandsOf(vis[r]).each([&](int x) { bc[x]++; owner[x] = r; });
            vector<int> donors;
            for (int r = 0; r < NP; r++) { bool u = false; for (int x = 0; x < NBR; x++) if (bc[x] == 1 && owner[x] == r) u = true; if (u) donors.push_back(r); }
            if (donors.empty()) return false;
            int q = donors[rnd(donors.size())];
            Mask give[MAXR];
            for (int x = 0; x < NBR; x++) {
                if (bc[x] != 1 || owner[x] != q) continue;
                int br = -1; double bd = 1e18;
                for (int r = 0; r < NP; r++) {
                    if (r == q) continue;
                    int d = 1 << 29;
                    for (int sp = 0; sp < NS; sp++) {
                        if (spotBrand[sp] != x) continue;
                        d = min(d, tb.t(0, st.pNode[r], sp));
                        for (int v : plan[h].R[r]) if (v >= 0) d = min<int>(d, tb.t(0, v, sp));
                    }
                    double dd = d + urand() * 12;
                    if (dd < bd) { bd = dd; br = r; }
                }
                if (br >= 0) give[br].set(x);
            }
            int before = 0; for (int r = 0; r < NP; r++) before += vis[r].count();
            g_rd[0]++;
            bool okAll = true;
            for (int r = 0; r < NP; r++) {
                if (!give[r].any()) continue;
                others(r, oS, cntO);
                Mask oB = brandsOf(oS);
                Mask own = allB & ~oB;  // loại chỉ r phủ (q vẫn còn phủ loại được cho nên không nằm ở đây)
                reoptRoute(h, r, own | give[r], cntO, st, ri);
                vis[r] = evalRoute(plan[h].R[r], st.pNode[r], st.pFuel[r], S, tb, ri, reserveOf(h, st, r), nullptr).vis;
                if (!((brandsOf(vis[r]) & give[r]) == give[r])) okAll = false;
            }
            if (okAll) g_rd[1]++;
            others(q, oS, cntO);
            reoptRoute(h, q, allB & ~brandsOf(oS), cntO, st, ri);
            vis[q] = evalRoute(plan[h].R[q], st.pNode[q], st.pFuel[q], S, tb, ri, reserveOf(h, st, q), nullptr).vis;
            int after = 0; Mask u; for (int r = 0; r < NP; r++) { after += vis[r].count(); u |= vis[r]; }
            g_rd[2] += before; g_rd[3] += after; if (after > before) g_rd[4]++;
            if (brandsOf(u) == allB) g_rd[5]++;
            return true;
        }
        int p = rnd(NP);
        others(p, oS, cntO);
        reoptRoute(h, p, allB & ~brandsOf(oS), cntO, st, ri);
        return true;
    }
    // ---------- --segdp: giải đúng một đoạn của lộ trình một xe bằng DP tập con.
    // Bỏ L (0..5) phần tử liên tiếp [i, j) của xe p; giữa node a (trước đoạn, thời điểm tA) và node b (sau đoạn, đến lúc tB)
    // chọn đường qua tập con của <= 12 spot ứng viên (spot bỏ ra + spot gần chưa ghé) có thời gian <= tB - tA (hoặc S - tA
    // nếu đoạn ở cuối), lớn nhất theo: 1000 * số loại cần (không xe khác / phần còn lại phủ) + số spot còn kho, rồi thời gian.
    // Bỏ qua xăng (SA ngoài đánh giá lại đầy đủ). Mạnh hơn hẳn chèn/xoá ngẫu nhiên cho orienteering một xe.
    bool segDP(int h) {
        const Tables& tb = *C.tb[h];
        int S = C.S[h], NP = C.NP;
        const DayStart& st = h ? cache[h - 1].end : s0;
        int p = rnd(NP);
        auto& R = plan[h].R[p];
        int n = R.size();
        if (n > MAXROUTE) return false;
        RefInfo ri; computeRef(plan[h], st, tb, S, ri);
        int arrT[MAXROUTE + 8], arrN[MAXROUTE + 8];
        evalRoute(R, st.pNode[p], st.pFuel[p], S, tb, ri, reserveOf(h, st, p), nullptr, arrT, arrN);
        int L = rnd(6), i = rnd(n + 1);
        if (i + L > n) L = n - i;
        int j = i + L;
        for (int k = i; k < j; k++) if (R[k] < 0) return false;
        int a, tA;
        if (i == 0) { a = st.pNode[p]; tA = 0; }
        else { if (arrT[i - 1] < 0) return false; a = arrN[i - 1]; tA = arrT[i - 1]; }
        int b = -1, budget;
        if (j < n && arrT[j] >= 0) { b = arrN[j]; budget = arrT[j] - tA; }
        else budget = S - tA;
        if (budget < 0) return false;
        Mask keepVis, oS; int cntO[MAXS] = {0};
        for (int q = 0; q < NP; q++) if (q != p) {
            Mask v = evalRoute(plan[h].R[q], st.pNode[q], st.pFuel[q], S, tb, ri, reserveOf(h, st, q), nullptr).vis;
            oS |= v; v.each([&](int x) { cntO[x]++; });
        }
        {
            vector<int16_t> rest; rest.reserve(n);
            for (int k = 0; k < n; k++) if (k < i || k >= j) rest.push_back(R[k]);
            keepVis = evalRoute(rest, st.pNode[p], st.pFuel[p], S, tb, ri, reserveOf(h, st, p), nullptr).vis;
        }
        Mask allB; for (int x = 0; x < NS; x++) allB |= spotBrandBit[x];
        Mask needB = allB & ~brandsOf(oS | keepVis);
        int cand[16], nc = 0;
        vector<pair<int, int>> pool;
        for (int x = 0; x < NS; x++) {
            if (keepVis.test(x)) continue;
            if (tb.t(0, a, x) > budget) continue;
            int d = tb.t(0, a, x) + (b >= 0 ? tb.t(0, x, b) : 0);
            bool removed = false; for (int k = i; k < j; k++) if (R[k] == x) removed = true;
            pool.push_back({removed ? -1 : d + rnd(4), x});
        }
        sort(pool.begin(), pool.end());
        for (auto& pr : pool) { if (nc >= 12) break; cand[nc++] = pr.second; }
        int bidx[MAXS]; int nb = 0; for (int x = 0; x < MAXS; x++) bidx[x] = -1;
        int sv[16], sbit[16];
        for (int k = 0; k < nc; k++) {
            int x = cand[k];
            sv[k] = cntO[x] < spotStock[x] ? 1 : 0;
            int br = spotBrand[x];
            if (needB.test(br)) { if (bidx[br] < 0) bidx[br] = nb++; sbit[k] = 1 << bidx[br]; } else sbit[k] = 0;
        }
        int M = 1 << nc;
        static thread_local vector<uint16_t>* dpP = nullptr; if (!dpP) dpP = new vector<uint16_t>();
        static thread_local vector<int8_t>* parP = nullptr; if (!parP) parP = new vector<int8_t>();
        auto& dp = *dpP; auto& par = *parP;  // MinGW: thread_local có destructor làm hỏng heap
        dp.assign((size_t)M * nc, 65535); par.assign((size_t)M * nc, -1);
        for (int k = 0; k < nc; k++) { int t0 = tb.t(0, a, cand[k]); if (t0 <= budget) dp[(size_t)(1 << k) * nc + k] = t0; }
        double bestV = -1; int bestM = 0, bestL = -1, bestT = 1 << 29;
        { int t0 = b >= 0 ? tb.t(0, a, b) : 0; if (t0 <= budget) { bestV = 0; bestT = t0; } }
        for (int m = 1; m < M; m++) {
            int vm = 0, bm = 0;
            for (int k = 0; k < nc; k++) if (m >> k & 1) { vm += sv[k]; bm |= sbit[k]; }
            double val = 1000.0 * __builtin_popcount(bm) + vm;
            for (int l = 0; l < nc; l++) {
                if (!(m >> l & 1)) continue;
                int tl = dp[(size_t)m * nc + l];
                if (tl > budget) continue;
                int tot = tl + (b >= 0 ? tb.t(0, cand[l], b) : 0);
                if (tot <= budget && (val > bestV || (val == bestV && tot < bestT))) { bestV = val; bestM = m; bestL = l; bestT = tot; }
                for (int k = 0; k < nc; k++) {
                    if (m >> k & 1) continue;
                    int nt = tl + tb.t(0, cand[l], cand[k]);
                    size_t id = (size_t)(m | 1 << k) * nc + k;
                    if (nt <= budget && nt < dp[id]) { dp[id] = nt; par[id] = l; }
                }
            }
        }
        if (bestV < 0) return false;
        vector<int16_t> seg;
        for (int m = bestM, l = bestL; m && l >= 0;) { seg.push_back(cand[l]); int pl = par[(size_t)m * nc + l]; m &= ~(1 << l); l = pl; }
        reverse(seg.begin(), seg.end());
        vector<int16_t> NRt(R.begin(), R.begin() + i);
        NRt.insert(NRt.end(), seg.begin(), seg.end());
        NRt.insert(NRt.end(), R.begin() + j, R.end());
        if (NRt == R) return false;
        R = NRt;
        return true;
    }
    // Thêm điểm hẹn tiếp xăng cho kế hoạch từ beam (bỏ qua xăng): xe thiếu xăng gặp xe tiếp tế 0 tại một spot trên chính
    // lộ trình của nó (không phải đi vòng), xe tiếp tế phải tới đó trước khi xe tuần tra tới. Thử mọi thứ tự các xe cần xăng,
    // mỗi xe chọn chỗ gặp muộn nhất / sớm nhất còn kịp; giữ kế hoạch có giá trị ngày cao nhất.
    void refuelRepair(int h, DayPlan& P) {
        if (C.NR == 0) return;
        const Tables& tb = *C.tb[h];
        int S = C.S[h], NP = C.NP;
        const DayStart& st = h ? cache[h - 1].end : s0;
        struct Need { int p; vector<int> ks; vector<int> at; };
        vector<Need> needs;
        for (int p = 0; p < NP; p++) {
            auto& R = P.R[p];
            int n = R.size(), cur = st.pNode[p], t = 0, f = 0, z = -1;
            vector<int> at(n), cf(n);
            for (int i = 0; i < n; i++) {
                if (R[i] < 0) { at[i] = t; cf[i] = f; continue; }
                t += tb.t(0, cur, R[i]); f += tb.f(0, cur, R[i]); cur = R[i];
                at[i] = t; cf[i] = f;
                if (z < 0 && f > st.pFuel[p]) z = i;
            }
            if (z < 0) continue;
            Need nd; nd.p = p;
            for (int k = z - 1; k >= 0; k--) {
                if (R[k] < 0) continue;
                if (cf[n - 1] - cf[k] <= FUEL) { nd.ks.push_back(k); nd.at.push_back(at[k]); }
            }
            if (z == 0 || nd.ks.empty()) continue;
            needs.push_back(nd);
        }
        if (needs.empty()) return;
        vector<int> ord(needs.size());
        for (size_t i = 0; i < ord.size(); i++) ord[i] = i;
        DayPlan bestP = P;
        double bestV = evalDay(C, h, P, st, C.matchBrands).val;
        do {
            for (int late = 0; late < 2; late++) {
                DayPlan Q = P;
                int sn = st.rNode[0], tf = 0;
                vector<pair<int, int>> ins;  // (p, k)
                Q.Q[0].clear();
                for (int id : ord) {
                    const Need& nd = needs[id];
                    int pick = -1;
                    // ks giảm dần theo k (muộn trước)
                    for (size_t c = 0; c < nd.ks.size(); c++) {
                        size_t cc = late ? c : nd.ks.size() - 1 - c;
                        int k = nd.ks[cc], a = nd.at[cc], node = P.R[nd.p][k];
                        if (a < tf) continue;
                        if (tf + tb.t(0, sn, node) <= a) { pick = cc; break; }
                    }
                    if (pick < 0) continue;
                    int k = nd.ks[pick], a = nd.at[pick], node = P.R[nd.p][k];
                    Q.Q[0].push_back({(int16_t)node, (int16_t)a});
                    ins.push_back({nd.p, k});
                    sn = node; tf = a;
                }
                if (Q.Q[0].empty()) Q.Q[0].push_back({(int16_t)st.rNode[0], (int16_t)S});
                for (auto& [pp, k] : ins) Q.R[pp].insert(Q.R[pp].begin() + k + 1, (int16_t)-1);
                double v = evalDay(C, h, Q, st, C.matchBrands).val;
                if (v > bestV) { bestV = v; bestP = Q; }
            }
        } while (next_permutation(ord.begin(), ord.end()));
        P = bestP;
    }
    // Kế hoạch ngày h từ beam từng xe: chọn một lộ trình mỗi xe (leo đồi theo tọa độ, vài lần khởi động ngẫu nhiên)
    // lớn nhất theo 1000 * số loại + Σ min(số xe ghé, kho).
    DayPlan opSeed(int h, int W) {
        const Tables& tb = *C.tb[h];
        int S = C.S[h], NP = C.NP;
        const DayStart& st = h ? cache[h - 1].end : s0;
        vector<vector<vector<int16_t>>> R(NP); vector<vector<Mask>> V(NP);
        for (int p = 0; p < NP; p++) opBeam(st.pNode[p], S, tb, W, 400, R[p], V[p]);
        auto value = [&](const vector<int>& ch) {
            int cnt[MAXS] = {0}; Mask u;
            for (int p = 0; p < NP; p++) { if (V[p].empty()) continue; const Mask& m = V[p][ch[p]]; u |= m; m.each([&](int x) { cnt[x]++; }); }
            int sv = 0; for (int x = 0; x < NS; x++) sv += min(cnt[x], spotStock[x]);
            return 1000.0 * brandsOf(u).count() + sv;
        };
        vector<int> best(NP, 0); double bv = value(best);
        for (int rs = 0; rs < 8; rs++) {
            vector<int> ch(NP, 0);
            if (rs) for (int p = 0; p < NP; p++) if (!V[p].empty()) ch[p] = rnd(min<int>(V[p].size(), 40));
            double cv = value(ch);
            for (bool imp = true; imp;) {
                imp = false;
                for (int p = 0; p < NP; p++)
                    for (int c = 0; c < (int)V[p].size(); c++) {
                        int old = ch[p]; ch[p] = c;
                        double v = value(ch);
                        if (v > cv + 1e-9) { cv = v; imp = true; } else ch[p] = old;
                    }
            }
            if (cv > bv) { bv = cv; best = ch; }
        }
        DayPlan P;
        P.R.assign(NP, {});
        P.Q.assign(C.NR, {});
        for (int p = 0; p < NP; p++) if (!R[p].empty()) P.R[p] = R[p][best[p]];
        for (int r = 0; r < C.NR; r++) P.Q[r].push_back({st.rNode[r], (int16_t)S});
        refuelRepair(h, P);
        if (getenv("OPSEED_DEBUG")) {
            { DayVal dz = evalDay(C, h, P, st, C.matchBrands); fprintf(stderr, "  opseed: value %.0f (with fuel %.1f serv %d endfuel", bv, dz.val, dz.serv); for (int p = 0; p < NP; p++) fprintf(stderr, " %d", dz.end.pFuel[p]); fprintf(stderr, ") cars"); }
            for (int p = 0; p < NP; p++) fprintf(stderr, " %d", V[p].empty() ? 0 : V[p][best[p]].count());
            fprintf(stderr, "\n");
        }
        return P;
    }
    // ---------- --rdv: điểm hẹn tiếp xăng không đi vòng. Chọn xe tuần tra p và một spot x trên lộ trình (tới lúc a);
    // xe tiếp tế r thêm điểm dừng {x, rời lúc a} (đúng thứ tự thời gian), xe p thêm mốc tiếp xăng ngay sau x
    // (có thể bỏ trước một mốc cũ). SA thường cần 2-3 bước ăn khớp (đổi node, đổi giờ, chèn mốc) nên gần như không tìm ra.
    bool rdvMove(int h) {
        if (C.NR == 0) return false;
        const Tables& tb = *C.tb[h];
        int S = C.S[h];
        const DayStart& st = h ? cache[h - 1].end : s0;
        int p = rnd(C.NP);
        auto& R = plan[h].R[p];
        int n = R.size();
        if (n == 0 || n > MAXROUTE) return false;
        RefInfo ri; computeRef(plan[h], st, tb, S, ri);
        int arrT[MAXROUTE + 8], arrN[MAXROUTE + 8];
        evalRoute(R, st.pNode[p], st.pFuel[p], S, tb, ri, reserveOf(h, st, p), nullptr, arrT, arrN);
        int cand[MAXROUTE + 8], nc = 0;
        for (int i = 0; i < n; i++) if (R[i] >= 0 && arrT[i] >= 0 && (i + 1 >= n || R[i + 1] >= 0)) cand[nc++] = i;
        if (!nc) return false;
        int i = cand[rnd(nc)], x = R[i], a = arrT[i];
        int r = rnd(C.NR);
        auto& Q = plan[h].Q[r];
        int nm = 0; for (int v : R) if (v < 0) nm++;
        if (nm > 0 && rnd(2)) {  // bỏ một mốc cũ
            vector<int> id; for (int k = 0; k < n; k++) if (R[k] < 0) id.push_back(k);
            int k = id[rnd(id.size())];
            R.erase(R.begin() + k);
            if (k < i) i--;
        } else if (nm >= 3) return false;
        // vị trí chèn trong lịch xe tiếp tế theo giờ rời
        int k = 0;
        while (k < (int)Q.size() && Q[k].leave <= a) k++;
        if ((int)Q.size() >= MAXST - 1) {
            if (Q.empty()) return false;
            int j = min<int>(k, Q.size() - 1);
            Q[j] = Stop{(int16_t)x, (int16_t)a};
        } else {
            Q.insert(Q.begin() + k, Stop{(int16_t)x, (int16_t)a});
        }
        R.insert(R.begin() + i + 1, (int16_t)(-1 - r));
        return true;
    }
    // ---------- --refpl: đặt lại các mốc tiếp xăng của xe p (giữ số mốc, đôi khi ±1) ở vị trí tốt nhất với lịch xe tiếp tế
    // hiện tại. Giá trị cục bộ: 1000 * loại cần + spot còn kho + xăng cuối (trọng số như giá cuối ngày) - thời gian - chết.
    bool refuelPlace(int h) {
        if (C.NR == 0) return false;
        const Tables& tb = *C.tb[h];
        int S = C.S[h], NP = C.NP;
        const DayStart& st = h ? cache[h - 1].end : s0;
        int p = rnd(NP);
        auto& R = plan[h].R[p];
        vector<int16_t> base; int16_t mk = -1; int m = 0;
        for (int v : R) { if (v < 0) { m++; mk = v; } else base.push_back(v); }
        int n = base.size();
        if (n == 0 || n > MAXROUTE) return false;
        int x = rnd(4);
        if (x == 0 && m < 3) m++;
        else if (x == 1 && m > 0) m--;
        if (m > 2) m = 2;
        if (mk == -1 && C.NR > 1) mk = (int16_t)(-1 - rnd(C.NR));
        RefInfo ri; computeRef(plan[h], st, tb, S, ri);
        int cntO[MAXS] = {0}; Mask oS, allB;
        for (int s2 = 0; s2 < NS; s2++) allB |= spotBrandBit[s2];
        for (int q = 0; q < NP; q++) if (q != p) {
            Mask v = evalRoute(plan[h].R[q], st.pNode[q], st.pFuel[q], S, tb, ri, reserveOf(h, st, q), nullptr).vis;
            oS |= v; v.each([&](int z) { cntO[z]++; });
        }
        Mask needB = allB & ~brandsOf(oS);
        int reserve = reserveOf(h, st, p);
        auto val = [&](const vector<int16_t>& T) {
            RouteRes rr = evalRoute(T, st.pNode[p], st.pFuel[p], S, tb, ri, reserve, nullptr);
            int g = 0; rr.vis.each([&](int z) { if (cntO[z] < spotStock[z]) g++; });
            return 1000.0 * (brandsOf(rr.vis) & needB).count() + g - 0.02 * rr.dead - 1e-4 * rr.endT + C.w.fuelKeep * rr.endF;
        };
        vector<int16_t> T, best; double bv = -1e18;
        if (m == 0) { best = base; bv = val(base); }
        else if (m == 1) {
            for (int a = 0; a <= n; a++) {
                T = base; T.insert(T.begin() + a, mk);
                double v = val(T); if (v > bv) { bv = v; best = T; }
            }
        } else {
            for (int a = 0; a <= n; a++)
                for (int b = a + 1; b <= n; b++) {
                    T = base; T.insert(T.begin() + b, mk); T.insert(T.begin() + a, mk);
                    double v = val(T); if (v > bv) { bv = v; best = T; }
                }
        }
        if (best == R) return false;
        R = best;
        return true;
    }
    // ---------- --tourls: tìm kiếm cục bộ thứ tự tour từng xe (ngày h). Đội bạn (day_polish.py): giải đúng 1 xe, đầu cuối
    // tự do, trên bài greedy của mình được Q03 871 -> 880 = DAU 2; khác biệt là sắp lại tour dài ~26 spot (2-opt, or-opt)
    // để dư vài bước rồi chèn thêm 1-2 spot. SA đổi thứ tự khó vì bước tiết kiệm thời gian không tăng giá trị ngay.
    // Mỗi xe: (1) leo đồi 2-opt + or-opt (khối 1-3, hai chiều) giữ số spot phục vụ được, giảm thời gian tới điểm cuối;
    // (2) chèn rẻ nhất spot chưa ghé (còn kho) nếu tăng số spot; lặp. Nhận lộ trình mới chỉ khi tổng giá trị kế hoạch tăng.
    static inline atomic<int> g_tourGain{0}, g_tourRej{0};
    static inline double g_tourMs = 0;  // --tourms: thời gian ILS mỗi lần gọi (chia đều các xe)
    static inline int g_tourLen = 3;  // --tourlen: độ dài khối or-opt tối đa
    int tourLS(int h, double ilsMs) {
        if (h >= (int)plan.size()) return 0;
        const Tables& tb = *C.tb[h];
        int S = C.S[h], NP = C.NP, acc = 0;
        double cur = evalAll();
        for (int p = 0; p < NP; p++) {
            const DayStart& st = h ? cache[h - 1].end : s0;
            RefInfo ri; computeRef(plan[h], st, tb, S, ri);
            int cntO[MAXS] = {0}; Mask oS, allB;
            for (int s2 = 0; s2 < NS; s2++) allB |= spotBrandBit[s2];
            for (int q = 0; q < NP; q++) if (q != p) {
                Mask v = evalRoute(plan[h].R[q], st.pNode[q], st.pFuel[q], S, tb, ri, reserveOf(h, st, q), nullptr).vis;
                oS |= v; v.each([&](int z) { cntO[z]++; });
            }
            Mask needB = allB & ~brandsOf(oS);
            int reserve = reserveOf(h, st, p);
            auto val = [&](const vector<int16_t>& T) {
                RouteRes rr = evalRoute(T, st.pNode[p], st.pFuel[p], S, tb, ri, reserve, nullptr);
                int g = 0; rr.vis.each([&](int z) { if (cntO[z] < spotStock[z]) g++; });
                return 1000.0 * (brandsOf(rr.vis) & needB).count() + g - 0.02 * rr.dead - 1e-3 * rr.endT + 1e-6 * rr.endF;
            };
            vector<int16_t> R = plan[h].R[p];
            if (R.size() < 2 || R.size() > MAXROUTE) continue;
            double bv = val(R);
            const double startV = bv;
            vector<int16_t> T;
            auto localOpt = [&](vector<int16_t>& X, double& xv) {
                for (int round = 0; round < 8; round++) {
                    bool any = false;
                    for (int pass = 0; pass < 20; pass++) {  // 2-opt + or-opt tới cực tiểu cục bộ
                        bool imp = false;
                        int n = X.size();
                        for (int i = 0; i + 1 < n; i++)
                            for (int j = i + 1; j < n; j++) {
                                T = X; reverse(T.begin() + i, T.begin() + j + 1);
                                double v = val(T); if (v > xv + 1e-9) { xv = v; X = T; imp = true; }
                            }
                        for (int len = 1; len <= g_tourLen; len++)
                            for (int i = 0; i + len <= n; i++)
                                for (int rv = 0; rv < (len > 1 ? 2 : 1); rv++)
                                    for (int j = 0; j <= n - len; j++) {
                                        if (j == i) continue;
                                        T = X;
                                        vector<int16_t> blk(T.begin() + i, T.begin() + i + len);
                                        if (rv) reverse(blk.begin(), blk.end());
                                        T.erase(T.begin() + i, T.begin() + i + len);
                                        T.insert(T.begin() + j, blk.begin(), blk.end());
                                        double v = val(T); if (v > xv + 1e-9) { xv = v; X = T; imp = true; }
                                    }
                        if (!imp) break;
                        any = true;
                    }
                    if ((int)X.size() >= MAXROUTE) break;  // chèn spot chưa ghé còn kho, vị trí tốt nhất
                    RouteRes rr = evalRoute(X, st.pNode[p], st.pFuel[p], S, tb, ri, reserve, nullptr);
                    double ib = xv; vector<int16_t> iR;
                    for (int sp = 0; sp < NS; sp++) {
                        if (rr.vis.test(sp) || cntO[sp] >= spotStock[sp]) continue;
                        for (int i = 0; i <= (int)X.size(); i++) {
                            T = X; T.insert(T.begin() + i, (int16_t)sp);
                            double v = val(T); if (v > ib + 1e-9) { ib = v; iR = T; }
                        }
                    }
                    if (iR.empty()) { if (!any) break; else continue; }
                    X = iR; xv = ib;
                }
            };
            localOpt(R, bv);
            // --tourms: ILS — nhiễu double-bridge / đảo đoạn dài rồi tối ưu cục bộ, giữ nếu tốt hơn (bước đơn lẻ không cải thiện)
            if (ilsMs > 0 && R.size() >= 8) {
                auto t0 = chrono::steady_clock::now();
                while (chrono::duration<double, milli>(chrono::steady_clock::now() - t0).count() < ilsMs / NP) {
                    vector<int16_t> X = R; int n = X.size();
                    if (rnd(2)) {
                        int c[3]; for (int k = 0; k < 3; k++) c[k] = 1 + rnd(n - 1);
                        sort(c, c + 3); if (c[0] == c[1] || c[1] == c[2]) continue;
                        vector<int16_t> Y(X.begin(), X.begin() + c[0]);
                        Y.insert(Y.end(), X.begin() + c[1], X.begin() + c[2]);
                        Y.insert(Y.end(), X.begin() + c[0], X.begin() + c[1]);
                        Y.insert(Y.end(), X.begin() + c[2], X.end());
                        X = Y;
                    } else {
                        int i = rnd(n), j = rnd(n); if (i > j) swap(i, j); if (j - i < 3) continue;
                        reverse(X.begin() + i, X.begin() + j + 1);
                        int k = rnd(n); if (k != i) { int16_t v = X[k]; X.erase(X.begin() + k); X.insert(X.begin() + rnd(X.size() + 1), v); }
                    }
                    double xv = val(X);
                    localOpt(X, xv);
                    if (xv > bv + 1e-9) { bv = xv; R = X; }
                }
            }
            if (bv <= startV + 1e-9) continue;
            auto saved = plan[h].R[p];
            plan[h].R[p] = R;
            double v = evalAll();
            if (v > cur + 1e-9) { cur = v; acc++; if (bv > startV + 0.5) g_tourGain++; }
            else { plan[h].R[p] = saved; evalAll(); if (bv > startV + 0.5) g_tourRej++; }
        }
        total = evalAll();
        return acc;
    }
    bool mutate(int h) {
        if (C.w.rdv > 0 && (int)(rng() % 10000) < C.w.rdv) return rdvMove(h);
        if (C.w.refpl > 0 && (int)(rng() % 10000) < C.w.refpl) return refuelPlace(h);
        if (C.w.segdp > 0 && (int)(rng() % 10000) < C.w.segdp) return segDP(h);
        if (C.w.reopt > 0 && (int)(rng() % 10000) < C.w.reopt) return reoptCar(h);
        DayPlan& P = plan[h];
        int NP = C.NP;
        int mv = rnd(93 + C.w.ruinPct);
        auto randRoute = [&]() { return rnd(NP); };
        if (mv < 16) {  // chèn spot
            int p = randRoute(); auto& R = P.R[p];
            if (R.size() >= MAXROUTE) return false;
            int s;
            if (!R.empty() && rnd(2)) { int v = R[rnd(R.size())]; s = v >= 0 && v < NS ? C.nearSpots[v][rnd(min<int>(6, C.nearSpots[v].size()))] : rnd(NS); }
            else s = rnd(NS);
            R.insert(R.begin() + rnd(R.size() + 1), (int16_t)s);
            return true;
        } else if (mv < 27) {  // xoá
            int p = randRoute(); auto& R = P.R[p];
            if (R.empty()) return false;
            R.erase(R.begin() + rnd(R.size()));
            return true;
        } else if (mv < 41) {  // relocate (có thể sang xe khác)
            int p = randRoute(); auto& R = P.R[p];
            if (R.empty()) return false;
            int i = rnd(R.size()); int16_t v = R[i]; R.erase(R.begin() + i);
            int q = rnd(3) ? randRoute() : p; auto& Q = P.R[q];
            Q.insert(Q.begin() + rnd(Q.size() + 1), v);
            return true;
        } else if (mv < 50 && C.w.clonePct > 0 && mv < 41 + C.w.clonePct) {  // nhân bản lộ trình xe q sang xe p
            // xe đứng cùng chỗ (hoặc gần) và kho đủ: lộ trình tốt nhất của một xe cũng tốt cho xe kia
            int p = randRoute(), q = randRoute();
            if (p == q || P.R[q].empty()) return false;
            P.R[p] = P.R[q];
            return true;
        } else if (mv < 50) {  // swap
            int p = randRoute(), q = randRoute();
            auto& A = P.R[p]; auto& B = P.R[q];
            if (A.empty() || B.empty()) return false;
            swap(A[rnd(A.size())], B[rnd(B.size())]);
            return true;
        } else if (mv < 60) {  // 2-opt
            int p = randRoute(); auto& R = P.R[p];
            if (R.size() < 2) return false;
            int i = rnd(R.size()), j = rnd(R.size());
            if (i > j) swap(i, j);
            if (i == j) return false;
            reverse(R.begin() + i, R.begin() + j + 1);
            return true;
        } else if (mv < 66) {  // or-opt: chuyển khối 2-3 phần tử
            int p = randRoute(); auto& R = P.R[p];
            if (R.size() < 3) return false;
            int len = 2 + rnd(2); if (len > (int)R.size()) len = R.size();
            int i = rnd(R.size() - len + 1);
            vector<int16_t> blk(R.begin() + i, R.begin() + i + len);
            R.erase(R.begin() + i, R.begin() + i + len);
            if (rnd(2)) reverse(blk.begin(), blk.end());
            int q = rnd(2) ? p : randRoute(); auto& Q = P.R[q];
            int j = rnd(Q.size() + 1);
            Q.insert(Q.begin() + j, blk.begin(), blk.end());
            return true;
        } else if (mv < 72) {  // thay spot bằng spot gần
            int p = randRoute(); auto& R = P.R[p];
            if (R.empty()) return false;
            int i = rnd(R.size());
            if (R[i] < 0 || R[i] >= NS) return false;
            R[i] = C.nearSpots[R[i]][rnd(min<int>(8, C.nearSpots[R[i]].size()))];
            return true;
        } else if (mv < 80) {  // điểm hẹn tiếp xăng: chèn / xoá
            if (C.NR == 0) return false;
            int p = randRoute(); auto& R = P.R[p];
            int nm = 0; for (int v : R) if (v < 0) nm++;
            if (nm > 0 && rnd(2)) {
                vector<int> id; for (int i = 0; i < (int)R.size(); i++) if (R[i] < 0) id.push_back(i);
                R.erase(R.begin() + id[rnd(id.size())]);
            } else {
                if (nm >= 3) return false;
                R.insert(R.begin() + rnd(R.size() + 1), (int16_t)(-1 - rnd(C.NR)));
            }
            return true;
        } else if (mv < 93) {  // lịch xe tiếp tế
            if (C.NR == 0) return false;
            int r = rnd(C.NR); auto& Q = P.Q[r];
            int x = rnd(4);
            if (x == 0 || Q.empty()) {  // đổi node
                if (Q.empty()) Q.push_back({(int16_t)pickNodeForStop(h), (int16_t)C.S[h]});
                else Q[rnd(Q.size())].node = pickNodeForStop(h);
            } else if (x == 1) {  // đổi giờ rời
                int k = rnd(Q.size());
                if (rnd(2)) Q[k].leave = rnd(C.S[h] + 1);
                else Q[k].leave = max(0, min(C.S[h], Q[k].leave + (rnd(21) - 10)));
            } else if (x == 2) {  // thêm điểm dừng
                if ((int)Q.size() >= MAXST - 1) return false;
                int k = rnd(Q.size() + 1);
                Q.insert(Q.begin() + k, Stop{(int16_t)pickNodeForStop(h), (int16_t)rnd(C.S[h] + 1)});
            } else {  // bỏ điểm dừng
                if (Q.size() <= 1) return false;
                Q.erase(Q.begin() + rnd(Q.size()));
            }
            return true;
        } else {  // ruin & recreate
            int x = rnd(3);
            if (x == 0) {  // bỏ ngẫu nhiên vài điểm
                int k = 2 + rnd(5);
                for (int t = 0; t < k; t++) { int p = randRoute(); auto& R = P.R[p]; if (!R.empty()) R.erase(R.begin() + rnd(R.size())); }
            } else if (x == 1) {  // xoá đuôi một lộ trình
                int p = randRoute(); auto& R = P.R[p];
                if (R.empty()) return false;
                R.resize(rnd(R.size()));
            } else {  // bỏ các spot trong một vùng
                int c = rnd(NS);
                for (int p = 0; p < NP; p++) {
                    auto& R = P.R[p];
                    vector<int16_t> nr;
                    for (int v : R) {
                        bool near = false;
                        if (v >= 0 && v < NS) for (int j = 0; j < 5 && j < (int)C.nearSpots[c].size(); j++) if (C.nearSpots[c][j] == v) near = true;
                        if (v == c) near = true;
                        if (!near) nr.push_back(v);
                    }
                    R = nr;
                }
            }
            evalFrom(h);
            greedyRepair(h, 1.0);
            return true;
        }
    }


    // ---------- đánh bóng tất định: thử hết chèn / thay / 2-opt trên ngày h, chỉ nhận cải thiện thật (--polish ms)
    // SA hay bỏ sót cải thiện +1 nhỏ; vét cạn quanh nghiệm cuối bắt được chúng. Giá trị gồm trọng số loại nên không mất D.
    void polish(int h, double ms) {
        auto t0 = chrono::steady_clock::now();
        auto late = [&]() { return chrono::duration<double, milli>(chrono::steady_clock::now() - t0).count() > ms; };
        double cur = evalAll();
        auto tryKeep = [&]() {  // gọi sau khi sửa plan[h]: giữ nếu tốt hơn, trả true
            double v = evalFrom(h);
            if (v > cur + 1e-7) { cur = v; return true; }
            return false;
        };
        for (int pass = 0; pass < 6 && !late(); pass++) {
            bool improved = false;
            for (int p = 0; p < C.NP && !late(); p++) {
                auto& R = plan[h].R[p];
                // chèn mọi spot chưa có trong lộ trình p vào mọi vị trí
                for (int sp = 0; sp < NS && !late(); sp++) {
                    bool has = false; for (int v : R) if (v == sp) has = true;
                    if (has || R.size() >= MAXROUTE) continue;
                    for (int i = 0; i <= (int)R.size(); i++) {
                        R.insert(R.begin() + i, (int16_t)sp);
                        if (tryKeep()) { improved = true; break; }
                        R.erase(R.begin() + i);
                    }
                }
                evalFrom(h);
                // thay một phần tử bằng spot khác
                for (int i = 0; i < (int)R.size() && !late(); i++) {
                    if (R[i] < 0) continue;
                    int16_t old = R[i];
                    for (int sp = 0; sp < NS; sp++) {
                        if (sp == old) continue;
                        R[i] = (int16_t)sp;
                        if (tryKeep()) { improved = true; old = R[i]; break; }
                    }
                    R[i] = old;
                }
                evalFrom(h);
                // 2-opt trong lộ trình
                for (int i = 0; i + 1 < (int)R.size() && !late(); i++)
                    for (int j = i + 1; j < (int)R.size(); j++) {
                        reverse(R.begin() + i, R.begin() + j + 1);
                        if (tryKeep()) { improved = true; continue; }
                        reverse(R.begin() + i, R.begin() + j + 1);
                    }
                evalFrom(h);
            }
            if (!improved) break;
        }
        total = evalAll();
    }
    void anneal(double ms, double T0 = 3.0, double T1 = 0.03) {
        evalAll();
        vector<DayPlan> best = plan;
        double bestV = total, cur = total;
        auto t0 = chrono::steady_clock::now();
        long it = 0;
        double T = T0, frac = 0;
        // --brand-relax f: trong phần f đầu, trọng số loại ngày tăng từ brandLow lên đủ; chỉ ghi nhận "tốt nhất" khi đã đủ trọng số.
        // SA với trọng số 1000 không đi qua được trạng thái thiếu một loại, nên không đổi được xe nào phủ loại hiếm.
        double rf = C.w.brandRelax;
        bool relaxed = rf > 0;
        while (true) {
            if ((it & 63) == 0) {
                frac = chrono::duration<double, milli>(chrono::steady_clock::now() - t0).count() / ms;
                if (frac >= 1) break;
                T = T0 * pow(T1 / T0, frac);
                if (relaxed) {
                    if (frac >= rf) {
                        relaxed = false; g_bscale = 1.0; cur = evalAll();
                        if (cur > bestV) { bestV = cur; best = plan; }
                    } else {
                        double lo = C.w.brandLow / C.w.brand;
                        g_bscale = lo * pow(1.0 / lo, frac / rf);
                        cur = evalAll();
                    }
                }
            }
            it++;
            int h = C.Hh == 1 ? 0 : (rnd(100) < 60 ? 0 : 1 + rnd(C.Hh - 1));
            savedPlan = plan[h];
            int nsc = C.Hh - h;
            for (int k = 0; k < nsc; k++) savedCache[k] = cache[h + k];
            if (!mutate(h)) { plan[h] = savedPlan; continue; }
            double nv = evalFrom(h);
            if (nv >= cur || urand() < exp((nv - cur) / T)) {
                cur = nv;
                if (!relaxed && nv > bestV) { bestV = nv; best = plan; }
            } else {
                plan[h] = savedPlan;
                for (int k = 0; k < nsc; k++) cache[h + k] = savedCache[k];
            }
        }
        if (relaxed) { g_bscale = 1.0; cur = evalAll(); if (cur > bestV) { bestV = cur; best = plan; } }
        g_bscale = 1.0;
        plan = best;
        evalAll();
        g_iters += it;
    }
};

// ============================================================ expand to commands
static vector<int> pathCells(const Tables& tb, int m, int fromNode, int toNode) {
    vector<int> cells;
    const SrcTab& s = tb.src[m][fromNode];
    int src = nodeCell[fromNode];
    for (int x = nodeCell[toNode]; x != src; x = s.pred[x]) { if (x < 0) { fprintf(stderr, "path broken\n"); exit(2); } cells.push_back(x); }
    cells.push_back(src);
    reverse(cells.begin(), cells.end());
    return cells;
}
static void appendPath(vector<int>& cmd, const vector<int>& cells) {
    for (size_t i = 0; i + 1 < cells.size(); i++) {
        int d = -1;
        for (int k = 0; k < 6; k++) if (nbr[cells[i]][k] == cells[i + 1]) d = k;
        if (d < 0) { fprintf(stderr, "non-adjacent\n"); exit(2); }
        cmd.push_back(d);
    }
}
static int pathTime(const vector<int>& cells, const vector<uint8_t>& st) {
    int t = 0;
    for (size_t i = 0; i + 1 < cells.size(); i++) t += stepCost(cells[i], st);
    return t;
}
static void pushWait(vector<int>& cmd, int w) { if (w > 0) cmd.push_back(-w); }

// lập lệnh cho ngày h của horizon
static vector<vector<int>> expandDay(const Ctx& C, const DayPlan& P, const DayStart& s, const vector<int>& patrolIds,
                                     const vector<int>& refIds, int h = 0) {
    const Tables& tb = *C.tb[h];
    int S = C.S[h];
    vector<vector<Seg>> segs(C.NP);
    RefInfo ri;
    evalDay(C, h, P, s, C.matchBrands, &segs, &ri);
    vector<vector<int>> cmds(NA);
    for (int p = 0; p < C.NP; p++) {
        vector<int>& cmd = cmds[patrolIds[p]];
        int t = 0;
        for (auto& g : segs[p]) {
            auto cells = pathCells(tb, g.metric, g.from, g.to);
            appendPath(cmd, cells);
            t += pathTime(cells, tb.st);
            pushWait(cmd, g.wait);
            t += g.wait;
        }
        pushWait(cmd, S - t);
        if (cmd.empty()) cmd.push_back(-S);
    }
    for (int r = 0; r < C.NR; r++) {
        vector<int>& cmd = cmds[refIds[r]];
        int pos = s.rNode[r], t = 0;
        for (int k = 0; k < ri.cnt[r]; k++) {
            auto cells = pathCells(tb, 0, pos, ri.node[r][k]);
            appendPath(cmd, cells);
            t += pathTime(cells, tb.st);
            int lv = ri.lv[r][k];
            pushWait(cmd, lv - t);
            t = max(t, lv);
            pos = ri.node[r][k];
        }
        pushWait(cmd, S - t);
        if (cmd.empty()) cmd.push_back(-S);
    }
    return cmds;
}

// ============================================================ whole match
struct MatchResult {
    bool ok = true; string err;
    int distinct = 0, D = 0, Q = 0;
    vector<int> dayB, dayS;
    vector<Mask> dayMask;
    vector<vector<vector<int>>> cmds;  // [day][agent]
    vector<int> kinds;
    bool better(const MatchResult& o) const {
        if (ok != o.ok) return ok;
        if (distinct != o.distinct) return distinct > o.distinct;
        if (D != o.D) return D > o.D;
        return Q > o.Q;
    }
};
struct RunOpt { double dayMs = 2000; int threads = 1; int horizon = 2; uint64_t seed = 1; bool verbose = false; bool predTraffic = false; int outer = 3; int stopAfter = 0; int beam = 1; int cands = 3; bool contest = false; double margin = 5; int rbeam = 1; int rcands = 6; int rdepth = 2; int rkeep = 2; double p1 = 0.45; bool reuse = true; bool terrSeed = true; double terrMs = 1500; int rdepthShort = 3; bool reserve = false; int banPen = 6; int banPenFar = 3; double fuelBefore = 0.05; string pairFile; Weights w; int autoMode = 0; string cacheFile; double coverFrac = 0.75; double coverMs = 400; int hardBusy = 2; double polishMs = 0; int recomb = 0; int opSeed = 0; double rootBonus = 0; };

struct MState {
    vector<AState> ag;
    vector<int> stay1, stay2;
    vector<DayPlan> carry;
    DayPlan lastPlan; DayStart lastStart; bool hasLast = false;
    Mask matchB;
    int Dsum = 0, Qsum = 0;
    vector<uint8_t> stOverride;  // trạng thái đường của ngày gốc lấy từ máy chủ (chế độ day); rỗng = tự tính
    vector<int> dayB, dayS;
    vector<vector<vector<int>>> cmds;
    double key = 0;
    uint64_t sig = 0;
    int predNext = -1;
};

struct Common {
    vector<vector<int>> terr;  // vùng: dãy spot theo thứ tự đường đi
    vector<vector<vector<int>>> terrByDay;   // vùng riêng cho từng ngày ngắn
    vector<vector<int>> anchorByDay;         // điểm neo của từng lộ trình (ngày gieo cố định)
    vector<char> fixedDay;                   // ngày gieo theo thứ tự cố định (không đảo chiều)
    vector<vector<uint8_t>> banByDay;        // ô đường cần tránh ở mỗi ngày (đặt trước cho ngày ngắn)
    const vector<uint8_t>* ban(int day) const { return day < (int)banByDay.size() && !banByDay[day].empty() ? &banByDay[day] : nullptr; }
    vector<int> pIds, rIds;
    int NP = 0, NR = 0;
    vector<vector<int>> nearSpots;
    vector<int> hubs;
};

// Tối ưu ngày d từ trạng thái ms trong dayMs mili-giây; trả về tối đa M trạng thái con (đã mô phỏng chính xác ngày d)
// Chia spot thành P đường đi, cực tiểu đường dài nhất (SA trên hoán vị + điểm cắt), dùng bảng đường thông thoáng
static vector<vector<int>> partitionSpots(const Tables& tb, int P, uint64_t seed, double ms) {
    mt19937_64 rng(seed);
    auto rnd = [&](int n) { return (int)(rng() % (uint64_t)n); };
    vector<int> perm(NS); iota(perm.begin(), perm.end(), 0);
    shuffle(perm.begin(), perm.end(), rng);
    vector<int> cuts;
    for (int i = 1; i < P; i++) cuts.push_back(i * NS / P);
    auto cost = [&](const vector<int>& pm, const vector<int>& ct) {
        int mx = 0, tot = 0, b = 0;
        for (int c = 0; c <= (int)ct.size(); c++) {
            int e = c < (int)ct.size() ? ct[c] : NS, t = 0;
            for (int i = b; i + 1 < e; i++) t += tb.t(0, pm[i], pm[i + 1]);
            mx = max(mx, t); tot += t; b = e;
        }
        return mx * 1000.0 + tot;
    };
    double cur = cost(perm, cuts), best = cur;
    vector<int> bp = perm, bc = cuts;
    auto t0 = chrono::steady_clock::now();
    for (long it = 0;; it++) {
        if ((it & 1023) == 0 && chrono::duration<double, milli>(chrono::steady_clock::now() - t0).count() > ms) break;
        double frac = chrono::duration<double, milli>(chrono::steady_clock::now() - t0).count() / ms;
        double T = 20000.0 * pow(0.0005, frac);
        vector<int> np = perm, nc = cuts;
        int r = rnd(10);
        if (r < 5) { int i = rnd(NS), j = rnd(NS); if (i > j) swap(i, j); reverse(np.begin() + i, np.begin() + j + 1); }
        else if (r < 8) { int i = rnd(NS); int v = np[i]; np.erase(np.begin() + i); np.insert(np.begin() + rnd(NS), v); }
        else if (P > 1) {
            int k = rnd(P - 1); nc[k] += rnd(2) ? 1 : -1;
            bool ok = true;
            for (int c = 0; c < P - 1; c++) if (nc[c] <= (c ? nc[c - 1] : 0) || nc[c] >= NS) ok = false;
            if (!ok) continue;
        }
        double nv = cost(np, nc);
        if (nv <= cur || exp((cur - nv) / T) > (rng() >> 11) * (1.0 / 9007199254740992.0)) {
            perm = np; cuts = nc; cur = nv;
            if (cur < best) { best = cur; bp = perm; bc = cuts; }
        }
    }
    vector<vector<int>> out;
    int b = 0;
    for (int c = 0; c <= (int)bc.size(); c++) {
        int e = c < (int)bc.size() ? bc[c] : NS;
        out.push_back(vector<int>(bp.begin() + b, bp.begin() + e));
        b = e;
    }
    fprintf(stderr, "  territories: max path %d steps\n", (int)(best / 1000));
    return out;
}
// Phủ loại: chọn một spot đại diện cho mỗi loại rồi chia thành P đường (xuất phát tự do), cực tiểu đường dài nhất.
// Đây là số bước một ngày cần để mỗi loại có ít nhất một xe ghé (đường thông, SA nên là ước lượng trên của tối ưu).
static int coverMakespan(const Tables& tb, int P, uint64_t seed, double ms) {
    mt19937_64 rng(seed);
    auto rnd = [&](int n) { return (int)(rng() % (uint64_t)n); };
    vector<vector<int>> of(NBR);
    for (int s = 0; s < NS; s++) of[spotBrand[s]].push_back(s);
    int B = NBR;
    if (P <= 0 || B == 0) return 0;
    vector<int> rep(B), perm(B);
    for (int b = 0; b < B; b++) rep[b] = of[b][rnd(of[b].size())];
    iota(perm.begin(), perm.end(), 0);
    shuffle(perm.begin(), perm.end(), rng);
    vector<int> cuts;
    for (int i = 1; i < P; i++) cuts.push_back(i * B / P);
    auto cost = [&](const vector<int>& pm, const vector<int>& ct, const vector<int>& rp) {
        int mx = 0, tot = 0, b = 0;
        for (int c = 0; c <= (int)ct.size(); c++) {
            int e = c < (int)ct.size() ? ct[c] : B, t = 0;
            for (int i = b; i + 1 < e; i++) t += tb.t(0, rp[pm[i]], rp[pm[i + 1]]);
            mx = max(mx, t); tot += t; b = e;
        }
        return mx * 1000.0 + tot;
    };
    double cur = cost(perm, cuts, rep), best = cur;
    auto t0 = chrono::steady_clock::now();
    for (long it = 0;; it++) {
        if ((it & 1023) == 0 && chrono::duration<double, milli>(chrono::steady_clock::now() - t0).count() > ms) break;
        double frac = chrono::duration<double, milli>(chrono::steady_clock::now() - t0).count() / ms;
        double T = 20000.0 * pow(0.0005, frac);
        vector<int> np = perm, nc = cuts, nr = rep;
        int r = rnd(12);
        if (r < 5) { int i = rnd(B), j = rnd(B); if (i > j) swap(i, j); reverse(np.begin() + i, np.begin() + j + 1); }
        else if (r < 8) { int i = rnd(B); int v = np[i]; np.erase(np.begin() + i); np.insert(np.begin() + rnd(B), v); }
        else if (r < 10) { int b = rnd(B); nr[b] = of[b][rnd(of[b].size())]; if (nr[b] == rep[b]) continue; }
        else if (P > 1) {
            int k = rnd(P - 1); nc[k] += rnd(2) ? 1 : -1;
            bool ok = true;
            for (int c = 0; c < P - 1; c++) if (nc[c] <= (c ? nc[c - 1] : 0) || nc[c] >= B) ok = false;
            if (!ok) continue;
        } else continue;
        double nv = cost(np, nc, nr);
        if (nv <= cur || exp((cur - nv) / T) > (rng() >> 11) * (1.0 / 9007199254740992.0)) {
            perm = np; cuts = nc; rep = nr; cur = nv;
            best = min(best, cur);
        }
    }
    return (int)(best / 1000);
}
// Gieo kế hoạch ngày theo vùng: ghép xe-vùng (vét cạn hoán vị), mỗi xe đi hết vùng từ đầu gần hơn
static DayPlan territorySeedFixed(const Common& cm, int day, const DayStart& s0, const Tables& tb, int S) {
    int P = cm.NP;
    DayPlan Pn; Pn.R.assign(P, {}); Pn.Q.assign(cm.NR, {});
    for (int r = 0; r < cm.NR; r++) Pn.Q[r].push_back({s0.rNode[r], (int16_t)S});
    const auto& T = cm.terrByDay[day];
    const auto& A = cm.anchorByDay[day];
    if ((int)T.size() != P) return Pn;
    vector<int> perm(P); iota(perm.begin(), perm.end(), 0);
    vector<int> best = perm; long long bc = 1LL << 60;  // long chỉ 32 bit trên Windows: 1L << 60 tràn, ghép luôn giữ hoán vị gốc
    do {
        long long mx = 0, sum = 0;
        for (int p = 0; p < P; p++) { long long c = tb.t(0, s0.pNode[p], A[perm[p]]); mx = max(mx, c); sum += c; }
        long long c = mx * 1000 + sum;
        if (c < bc) { bc = c; best = perm; }
    } while (next_permutation(perm.begin(), perm.end()));
    for (int p = 0; p < P; p++) {
        int k = best[p];
        if (A[k] != T[k].front() && s0.pNode[p] != A[k]) Pn.R[p].push_back(A[k]);
        for (int x : T[k]) Pn.R[p].push_back(x);
    }
    return Pn;
}
static DayPlan territorySeed(const Common& cm, const DayStart& s0, const Tables& tb, int S) {
    int P = cm.NP;
    DayPlan Pn; Pn.R.assign(P, {}); Pn.Q.assign(cm.NR, {});
    for (int r = 0; r < cm.NR; r++) Pn.Q[r].push_back({s0.rNode[r], (int16_t)S});
    if ((int)cm.terr.size() != P) return Pn;
    vector<int> perm(P); iota(perm.begin(), perm.end(), 0);
    auto endCost = [&](int p, int t) {
        const auto& v = cm.terr[t];
        if (v.empty()) return 0;
        return min(tb.t(0, s0.pNode[p], v.front()), tb.t(0, s0.pNode[p], v.back()));
    };
    vector<int> best = perm; int bc = 1 << 30;
    do {
        int c = 0;
        for (int p = 0; p < P; p++) c = max(c, endCost(p, perm[p])) ;
        int sum = 0; for (int p = 0; p < P; p++) sum += endCost(p, perm[p]);
        c = c * 1000 + sum;
        if (c < bc) { bc = c; best = perm; }
    } while (next_permutation(perm.begin(), perm.end()));
    for (int p = 0; p < P; p++) {
        auto v = cm.terr[best[p]];
        if (!v.empty() && tb.t(0, s0.pNode[p], v.back()) < tb.t(0, s0.pNode[p], v.front())) reverse(v.begin(), v.end());
        for (int x : v) Pn.R[p].push_back(x);
    }
    return Pn;
}

// Số spot một xe ghé được trong S bước khi xuất phát ở node k (chèn rẻ nhất, không tính spot đang đứng).
// Ước lượng tiềm năng phần ăn ngày sau horizon theo vị trí cuối ngày; tính một lần cho mọi node.
static vector<float> nextDayValue(const Tables& tb, int S) {
    vector<float> out(K, 0.0f);
    vector<int> route; vector<char> used(NS);
    for (int k = 0; k < K; k++) {
        route.assign(1, k);
        fill(used.begin(), used.end(), 0);
        if (k < NS) used[k] = 1;
        int tcur = 0, got = 0;
        for (;;) {
            int best = 1 << 29, bs = -1, bi = -1;
            for (int sp = 0; sp < NS; sp++) {
                if (used[sp]) continue;
                for (int i = 1; i <= (int)route.size(); i++) {
                    int a = route[i - 1], dl = tb.t(0, a, sp);
                    if (i < (int)route.size()) dl += tb.t(0, sp, route[i]) - tb.t(0, a, route[i]);
                    if (dl < best) { best = dl; bs = sp; bi = i; }
                }
            }
            if (bs < 0 || tcur + best > S) break;
            route.insert(route.begin() + bi, bs); used[bs] = 1; tcur += best; got++;
        }
        out[k] = (float)got;
    }
    return out;
}

static int g_rounds = 1;  // --rounds
static double g_fuelShort = 0;  // --fuel-short
static int g_tourLS = 0;  // --tourls
// --hshort M: ngày đứng trước ngày ngắn lập cùng ngày mai (horizon 2) để SA đổi một ít suất hôm nay lấy vị trí cuối
// tốt cho ngày ngắn (DAU 2 hơn mình nhiều nhất ở ngày ngắn nhất: Q06 d6 56/49). 1 = mọi lần mở rộng, 2 = chỉ lượt
// sinh gốc (salt < 1000), 3 = gốc trộn: nửa thời gian horizon 1 + nửa horizon 2, beam nhìn trước chọn.
static int g_hShort = 0;
static double g_hFrac = 0.85;  // --hshort-frac: ngưỡng ngày ngắn cho --hshort (phần trung bình số bước)
static int g_crn = 0;  // --crn: các nút cùng tầng beam dùng chung salt (so sánh công bằng hơn)
static bool nextIsShort(int d, double frac) {
    if (d + 1 >= D) return false;
    double mean = 0; for (int x : daySteps) mean += x; mean /= D;
    return daySteps[d + 1] < frac * mean;
}
static atomic<int> g_tourAcc{0};
static vector<MState> expandState(const Common& cm, const MState& ms, int d, const RunOpt& opt, double dayMs, int M, uint64_t salt) {
    const vector<int>& pIds = cm.pIds; const vector<int>& rIds = cm.rIds;
    int NP = cm.NP, NR = cm.NR;
    vector<MState> children;
    vector<uint8_t> st = !ms.stOverride.empty() ? ms.stOverride : statusFrom(d >= 1 ? &ms.stay1 : nullptr, d >= 2 ? &ms.stay2 : nullptr);
    Tables tb, tbNext;
    buildTables(tb, st, opt.threads, cm.ban(d), opt.banPen);
    Ctx C;
    int hz = opt.horizon;
    if ((g_hShort == 1 || (g_hShort == 2 && salt < 1000)) && nextIsShort(d, g_hFrac)) hz = max(hz, 2);
    C.Hh = min(hz, D - d);
    bool usePred = opt.predTraffic && d >= 1 && C.Hh > 1;
    if (usePred) buildTables(tbNext, statusFrom(&ms.stay1, &ms.stay1), opt.threads, cm.ban(d + 1), opt.banPen);
    for (int h = 0; h < C.Hh; h++) { C.S.push_back(daySteps[d + h]); C.tb.push_back(h > 0 && usePred ? &tbNext : &tb); }
    C.reserveNum.resize(C.Hh); C.reserveDen.resize(C.Hh);
    for (int h = 0; h < C.Hh; h++) {
        int rem = 0;
        for (int k = d + h; k < D; k++) rem += daySteps[k];
        C.reserveNum[h] = daySteps[d + h];
        C.reserveDen[h] = (d + h == D - 1) ? 0 : rem;
    }
    C.endIsMatchEnd = (d + C.Hh == D);
    C.nextS = d + C.Hh < D ? daySteps[d + C.Hh] : 0;
    if (opt.w.nextServ > 0 && C.nextS > 0) C.nextVal = nextDayValue(*C.tb[C.Hh - 1], C.nextS);
    {
        double mean = 0; for (int x : daySteps) mean += x; mean /= D;
        C.roadW.assign(C.Hh, 0.0);
        for (int h = 0; h < C.Hh; h++) {
            int dd = d + h, mn = 1 << 29;
            for (int k = dd + 1; k <= dd + 2 && k < D; k++) mn = min(mn, daySteps[k]);
            if (mn < opt.w.shortFrac * mean && daySteps[dd] >= opt.w.shortFrac * mean) C.roadW[h] = opt.w.road;
        }
    }
    C.fuelW.assign(C.Hh, 0.0);
    for (int h = 0; h < C.Hh; h++) {
        int nx = d + h + 1;
        if (nx < D && nx < (int)cm.fixedDay.size() && cm.fixedDay[nx]) C.fuelW[h] = opt.fuelBefore;
        else if (g_fuelShort > 0 && nx < D) {  // --fuel-short: không có khung vẫn giữ xăng trước ngày ngắn
            double mean = 0; for (int x : daySteps) mean += x; mean /= D;
            if (daySteps[nx] < opt.w.shortFrac * mean) C.fuelW[h] = g_fuelShort;
        }
    }
    C.matchBrands = ms.matchB;
    C.NP = NP; C.NR = NR; C.hubs = cm.hubs; C.nearSpots = cm.nearSpots; C.w = opt.w;
    DayStart s0;
    for (int p : pIds) { s0.pNode.push_back(cellNode[ms.ag[p].pos]); s0.pFuel.push_back(ms.ag[p].fuel); }
    for (int r : rIds) s0.rNode.push_back(cellNode[ms.ag[r].pos]);
    for (auto x : s0.pNode) if (x < 0) { fprintf(stderr, "agent not on node\n"); exit(3); }
    for (auto x : s0.rNode) if (x < 0) { fprintf(stderr, "ref not on node\n"); exit(3); }

    int outer = (opt.predTraffic && C.Hh > 1) ? max(1, opt.outer) : 1;
    vector<unique_ptr<Tables>> tbLook(C.Hh);
    vector<DayPlan> warm;
    vector<Search*> finals;
    for (int it = 0; it < outer; it++) {
        int T = max(1, opt.threads);
        // --rounds R (chỉ lượt gốc, salt 0): R đợt nối tiếp, mỗi đợt T luồng SA độc lập với 1/R thời gian -> T*R lời giải,
        // giữ số gốc như cũ (tốt nhất theo total). Nhiều luồng giúp (4→8→16: 5575/5584/5601) còn nhiều thời gian thì không.
        int RR = (salt == 0 && g_rounds > 1) ? g_rounds : 1;
        vector<Search*> ss(T * RR, nullptr);
        for (int rr = 0; rr < RR; rr++) {
        vector<thread> th;
        for (int k0 = 0; k0 < T; k0++) {
            th.emplace_back([&, k0, rr]() {
                int k = k0 + rr * T;
                Search* S = new Search(C, s0, opt.seed * 1000003ULL + d * 7919ULL + k * 104729ULL + it * 31ULL + salt * 15485863ULL);
                DayPlan empty;
                empty.R.assign(C.NP, {});
                empty.Q.assign(C.NR, {});
                S->plan.assign(C.Hh, empty);
                S->cache.resize(C.Hh);
                S->evalFrom(0);
                int mode = k % 3;
                if (it > 0 && k % 4 != 3) {
                    S->plan = warm;
                    S->evalAll();
                } else {
                    for (int h = 0; h < C.Hh; h++) {
                        int dd = d + h;
                        bool fixedSeed = dd < (int)cm.fixedDay.size() && cm.fixedDay[dd] && (k % 3 == 2);
                        if (h == 0 && opt.opSeed > 0 && salt < 1000 && T > 1 && k % 3 == 1) {  // chỉ gốc ngày hiện tại, không ở nhìn trước
                            S->plan[0] = S->opSeed(0, opt.opSeed);
                            S->evalFrom(0);
                            S->greedyRepair(0, 0.0);
                        } else if (fixedSeed) {
                            const DayStart& stH = h ? S->cache[h - 1].end : s0;
                            S->plan[h] = territorySeedFixed(cm, dd, stH, *C.tb[h], C.S[h]);
                            S->evalFrom(h);
                            S->greedyRepair(h, 0.0);
                        } else if (h == 0 && opt.terrSeed && (k % 6 == 5)) {
                            Common cm2 = cm;
                            if (d < (int)cm.terrByDay.size() && !cm.terrByDay[d].empty()) cm2.terr = cm.terrByDay[d];
                            S->plan[0] = territorySeed(cm2, s0, *C.tb[0], C.S[0]);
                            S->evalFrom(0);
                            S->greedyRepair(0, 0.0);
                        } else if (h == 0 && mode == 1 && ms.hasLast) {
                            S->plan[0] = Search::reversedOf(ms.lastPlan, ms.lastStart, NP, NR, s0, C.S[0]);
                            S->evalFrom(0);
                            S->greedyRepair(0, 0.0);
                        } else if (h < (int)ms.carry.size() && (mode == 0 || h > 0)) {
                            S->plan[h] = ms.carry[h];
                            S->evalFrom(h);
                            S->greedyRepair(h, 0.0);
                        } else if (h > 0 && (k / 3) % 2 == 1) {
                            S->initDayReverse(h);
                        } else {
                            S->initDay(h);
                        }
                        S->evalFrom(h);
                    }
                }
                double pol = (it + 1 == outer && opt.polishMs > 0) ? min(opt.polishMs, 0.3 * dayMs / outer) : 0.0;
                double tms = g_tourLS ? min(Search::g_tourMs, 0.3 * dayMs / outer / RR) : 0.0;
                S->anneal(dayMs / outer / RR - pol - tms);
                if (g_tourLS) { int a = S->tourLS(0, tms); if (a) g_tourAcc += a; }
                if (pol > 0) S->polish(0, pol);
                ss[k] = S;
            });
        }
        for (auto& x : th) x.join();
        }
        sort(ss.begin(), ss.end(), [](Search* x, Search* y) { return x->total > y->total; });
        if (opt.recomb && T > 1 && it + 1 == outer) {
            // --recomb: các luồng giải cùng bài; xe gần như độc lập (kho đủ) nên lộ trình tốt nhất của từng xe có thể
            // nằm ở các luồng khác nhau. Leo đồi theo tọa độ: thay lộ trình xe p (hoặc lịch xe tiếp tế) của bản tốt nhất
            // bằng bản của luồng khác, giữ nếu tổng giá trị tăng.
            Search* B = ss[0];
            double before = B->total;
            if (getenv("RECOMB_DEBUG")) {
                for (int k = 0; k < T; k++) {
                    RefInfo ri; computeRef(ss[k]->plan[0], s0, *C.tb[0], C.S[0], ri);
                    fprintf(stderr, "  d%d thr %d total %.2f cars:", d + 1, k, ss[k]->total);
                    for (int p = 0; p < NP; p++) fprintf(stderr, " %d", evalRoute(ss[k]->plan[0].R[p], s0.pNode[p], s0.pFuel[p], C.S[0], *C.tb[0], ri, 0, nullptr).vis.count());
                    fprintf(stderr, "\n");
                }
            }
            for (int round = 0; round < 4; round++) {
                bool imp = false;
                for (int p = 0; p < NP; p++)
                    for (int k = 1; k < T; k++) {
                        if (ss[k]->plan[0].R[p] == B->plan[0].R[p]) continue;
                        auto saved = B->plan[0].R[p];
                        double old = B->total;
                        B->plan[0].R[p] = ss[k]->plan[0].R[p];
                        if (B->evalAll() > old + 1e-9) imp = true;
                        else { B->plan[0].R[p] = saved; B->evalAll(); }
                    }
                for (int k = 1; k < T; k++) {
                    if (NR == 0) break;
                    auto saved = B->plan[0].Q;
                    double old = B->total;
                    B->plan[0].Q = ss[k]->plan[0].Q;
                    if (B->evalAll() > old + 1e-9) imp = true;
                    else { B->plan[0].Q = saved; B->evalAll(); }
                }
                if (!imp) break;
            }
            if (B->total > before + 1e-9) g_recomb++;
        }
        int keepN = (it + 1 == outer) ? min<int>(max(1, M) * 2, T) : 1;
        for (int k = keepN; k < (int)ss.size(); k++) delete ss[k];
        for (auto p : finals) delete p;
        finals.assign(ss.begin(), ss.begin() + keepN);
        warm = finals[0]->plan;
        if (it + 1 < outer) {
            vector<vector<int>> stays;
            vector<AState> cur = ms.ag;
            DayStart ds = s0;
            bool okp = true;
            for (int h = 0; h < C.Hh - 1 && okp; h++) {
                auto cmx = expandDay(C, finals[0]->plan[h], ds, pIds, rIds, h);
                SimOut so2 = simDay(cur, cmx, C.tb[h]->st, C.S[h]);
                if (!so2.ok) { okp = false; break; }
                stays.push_back(so2.stay);
                cur = so2.end;
                for (int p = 0; p < NP; p++) { ds.pNode[p] = cellNode[cur[pIds[p]].pos]; ds.pFuel[p] = cur[pIds[p]].fuel; }
                for (int r = 0; r < NR; r++) ds.rNode[r] = cellNode[cur[rIds[r]].pos];
                for (auto x : ds.pNode) if (x < 0) okp = false;
                for (auto x : ds.rNode) if (x < 0) okp = false;
            }
            if (okp) {
                for (int h = 1; h < C.Hh; h++) {
                    const vector<int>* a2 = &stays[h - 1];
                    const vector<int>* b2 = h >= 2 ? &stays[h - 2] : (d >= 1 ? &ms.stay1 : nullptr);
                    tbLook[h].reset(new Tables());
                    buildTables(*tbLook[h], statusFrom(a2, b2), opt.threads, cm.ban(d + h), opt.banPen);
                    C.tb[h] = tbLook[h].get();
                }
            }
        }
    }
    vector<uint64_t> seen;
    for (Search* F : finals) {
        if ((int)children.size() >= M) break;
        auto cmds = expandDay(C, F->plan[0], s0, pIds, rIds);
        SimOut so = simDay(ms.ag, cmds, st, daySteps[d]);
        if (!so.ok) { fprintf(stderr, "  [warn] day %d candidate invalid: %s\n", d + 1, so.err.c_str()); continue; }
        uint64_t sg = 1469598103934665603ULL;
        for (auto& a2 : so.end) { sg = (sg ^ (uint64_t)a2.pos) * 1099511628211ULL; sg = (sg ^ (uint64_t)a2.fuel) * 1099511628211ULL; }
        sg ^= ((uint64_t)so.servings << 40) ^ (so.brandMask.hash() << 7);
        if (find(seen.begin(), seen.end(), sg) != seen.end()) continue;
        seen.push_back(sg);
        MState ch = ms;
        ch.stOverride.clear();
        int b = so.brandMask.count();
        ch.dayB.push_back(b); ch.dayS.push_back(so.servings);
        ch.Dsum += b; ch.Qsum += so.servings;
        ch.matchB |= so.brandMask;
        ch.cmds.push_back(cmds);
        ch.ag = so.end;
        ch.stay2 = ms.stay1; ch.stay1 = so.stay;
        ch.carry.assign(F->plan.begin() + 1, F->plan.end());
        ch.lastPlan = F->plan[0]; ch.lastStart = s0; ch.hasLast = true;
        ch.key = 3000.0 * ch.matchB.count() + 1000.0 * ch.Dsum + ch.Qsum + (F->total - F->cache[0].val);
        ch.sig = sg;
        ch.predNext = C.Hh > 1 ? F->cache[1].brands : -1;
        children.push_back(std::move(ch));
    }
    for (auto p : finals) delete p;
    return children;
}

// Thiết lập chung: vùng, đặt trước đường cho ngày ngắn, khung cặp ngày, tự chọn khó/dễ (--auto).
// Phân vùng tốn thời gian và phụ thuộc đồng hồ, nên được lưu vào opt.cacheFile cho các lần gọi theo ngày.
struct SetupCache { bool ok = false; vector<vector<int>> terr; vector<vector<vector<int>>> terrByDay; };
static void writeTerr(ostream& f, const vector<vector<int>>& t) {
    f << t.size() << "\n";
    for (auto& v : t) { f << v.size(); for (int x : v) f << " " << x; f << "\n"; }
}
static bool readTerr(istream& f, vector<vector<int>>& t) {
    size_t n;
    if (!(f >> n) || n > 64) return false;
    t.assign(n, {});
    for (auto& v : t) {
        size_t m;
        if (!(f >> m) || m > (size_t)NS) return false;
        v.resize(m);
        for (auto& x : v) { f >> x; if (x < 0 || x >= NS) return false; }
    }
    return (bool)f;
}
static SetupCache loadCache(const string& path, int NP) {
    SetupCache c;
    if (path.empty()) return c;
    ifstream f(path);
    if (!f) return c;
    string tag; int np = -1, dd = -1, ns = -1;
    f >> tag >> np >> dd >> ns;
    if (tag != "hexcache" || np != NP || dd != D || ns != NS) return c;
    if (!readTerr(f, c.terr)) return c;
    c.terrByDay.assign(D, {});
    for (int d = 0; d < D; d++) if (!readTerr(f, c.terrByDay[d])) return c;
    c.ok = true;
    return c;
}
static void saveCache(const string& path, int NP, const vector<vector<int>>& terr, const vector<vector<vector<int>>>& byDay) {
    if (path.empty()) return;
    string tmp = path + ".tmp";
    {
        ofstream f(tmp);
        f << "hexcache " << NP << " " << D << " " << NS << "\n";
        writeTerr(f, terr);
        for (int d = 0; d < D; d++) writeTerr(f, d < (int)byDay.size() ? byDay[d] : vector<vector<int>>{});
    }
    remove(path.c_str());
    rename(tmp.c_str(), path.c_str());
}
static bool isShort(int d, const RunOpt& opt) {
    double mean = 0; for (int x : daySteps) mean += x; mean /= D;
    return daySteps[d] < opt.w.shortFrac * mean;
}
static Common setupCommon(const vector<int>& kinds, RunOpt& opt, int fromDay = 0) {
    Common cm;
    for (int i = 0; i < NA; i++) (kinds[i] == 0 ? cm.pIds : cm.rIds).push_back(i);
    cm.NP = cm.pIds.size(); cm.NR = cm.rIds.size();
    if (cm.NP == 0) return cm;
    cm.nearSpots.resize(NS);
    {
        vector<uint8_t> smooth(NC, 0);
        for (int s = 0; s < NS; s++) {
            SrcTab o; dijkstra(spotPos[s], smooth, 0, o);
            vector<pair<int, int>> v;
            for (int q = 0; q < NS; q++) if (q != s) v.push_back({o.t[spotPos[q]], q});
            sort(v.begin(), v.end());
            for (auto& x : v) cm.nearSpots[s].push_back(x.second);
        }
    }
    for (int i = 0; i < K; i++) if (cellT[nodeCell[i]] != ROAD) cm.hubs.push_back(i);
    SetupCache cache = loadCache(opt.cacheFile, cm.NP);
    bool dirty = false;
    vector<vector<vector<int>>> cacheByDay(D);
    if (opt.terrSeed) {
        if (cache.ok && !cache.terr.empty()) cm.terr = cache.terr;
        else {
            Tables t0; buildTables(t0, vector<uint8_t>(NC, 0), opt.threads);
            cm.terr = partitionSpots(t0, cm.NP, opt.seed * 31 + 7, opt.terrMs);
            dirty = true;
        }
    }
    // Khung cặp ngày ngắn từ pair_study (--pair/--pair-wait: một hoặc nhiều file, cách nhau dấu phẩy).
    // File thiếu/hỏng/không khớp/chồng ngày với khung khác thì bỏ qua (ngày đó dùng đặt trước đường tuần tự).
    struct PairFrame { int a, b; vector<vector<int>> A, B; vector<uint8_t> RA, RB; };
    vector<PairFrame> frames;
    vector<char> inPair(D, 0);
    {
        stringstream list(opt.pairFile);
        string path;
        while (getline(list, path, ',')) {
            if (path.empty()) continue;
            ifstream pf(path);
            PairFrame fr;
            string tag; int n = 0;
            bool good = (bool)pf;
            if (good) { pf >> tag >> fr.a >> fr.b; good = pf && tag == "days" && fr.a >= 1 && fr.b == fr.a + 1 && fr.b < D; }
            if (good && (inPair[fr.a] || inPair[fr.b])) good = false;
            for (int part = 0; part < 2 && good; part++) {
                auto& V = part ? fr.B : fr.A;
                pf >> tag >> n;
                if (!pf || n != cm.NP) { good = false; break; }
                V.resize(n);
                for (auto& v : V) {
                    int len; pf >> len;
                    if (!pf || len <= 0 || len > NS) { good = false; break; }
                    v.resize(len);
                    for (auto& x : v) { pf >> x; if (!pf || x < 0 || x >= NS) good = false; }
                }
            }
            fr.RA.assign(NC, 0); fr.RB.assign(NC, 0);
            for (int part = 0; part < 2 && good; part++) {
                auto& R = part ? fr.RB : fr.RA;
                pf >> tag >> n;
                if (!pf || n < 0) { good = false; break; }
                for (int i = 0; i < n; i++) { int c; pf >> c; if (!pf || c < 0 || c >= NC) { good = false; break; } R[c] = 1; }
            }
            if (!good) { fprintf(stderr, "  pair file %s missing/invalid: ignored\n", path.c_str()); continue; }
            inPair[fr.a] = inPair[fr.b] = 1;
            frames.push_back(std::move(fr));
        }
    }
    if (!frames.empty()) {
        cm.terrByDay.resize(D); cm.anchorByDay.assign(D, {}); cm.fixedDay.assign(D, 0);
        for (auto& fr : frames) {
            cm.terrByDay[fr.a] = fr.A; cm.terrByDay[fr.b] = fr.B;
            for (auto& v : fr.A) cm.anchorByDay[fr.a].push_back(v.front());
            for (auto& v : fr.A) cm.anchorByDay[fr.b].push_back(v.back());
            cm.fixedDay[fr.a] = cm.fixedDay[fr.b] = 1;
            fprintf(stderr, "  pair plan days %d-%d loaded (roads %d / %d)\n", fr.a + 1, fr.b + 1,
                    (int)count(fr.RA.begin(), fr.RA.end(), 1), (int)count(fr.RB.begin(), fr.RB.end(), 1));
        }
    }
    if (opt.autoMode == 2) {
        // Chỉ HARD khi D bị đe doạ: số bước cần để phủ mọi loại (coverMakespan, chia cho số xe tuần tra) so với ngày
        // ít bước nhất, hoặc ngưỡng tắc thực (busy × players) thấp. Còn lại dễ (horizon 1, không đặt trước đường):
        // cùng D mà Q cao hơn hẳn. Quyết định lưu vào <cache>.mode để các lần gọi theo ngày khỏi tính lại.
        int hard = -1, mk = -1, minS = *min_element(daySteps.begin(), daySteps.end());
        string mf = opt.cacheFile.empty() ? "" : opt.cacheFile + ".mode";
        if (!mf.empty()) { ifstream f(mf); string tag; int v, m; if (f >> tag >> v >> m && tag == "mode") { hard = v; mk = m; } }
        if (hard < 0) {
            Tables t0; buildTables(t0, vector<uint8_t>(NC, 0), opt.threads);
            mk = coverMakespan(t0, cm.NP, opt.seed * 17 + 3, opt.coverMs);
            hard = (mk > opt.coverFrac * minS || BUSY * PLAYERS <= opt.hardBusy) ? 1 : 0;
            if (!mf.empty()) { ofstream f(mf); f << "mode " << hard << " " << mk << "\n"; }
        }
        fprintf(stderr, "  auto2: cover %d / min day %d = %.2f, busy %d -> %s\n", mk, minS, (double)mk / minS,
                BUSY * PLAYERS, hard ? "HARD" : "easy");
        if (hard) { opt.reserve = true; opt.horizon = 2; }
        else { opt.reserve = false; opt.horizon = 1; }
    } else if (opt.autoMode) {
        // Luôn HARD (đặt trước đường, horizon 2), có hay không có khung cặp ngày. Đo 1 lượt day 25 s/ngày, 7 luồng,
        // không khung: m28_q1/gen_p28_0/gen_p28_1/m28_q4 × 4 seed tổng D 5065 vs dễ 5050 (9 hơn, 2 thua, 5 hoà);
        // gen_lowfuel_1 +3,5 D, gen_old_0 +0,5, edge_na8_d7_s45 và gen_small_0 hoà (2 seed). U max mọi lượt.
        // Đổi lại Q thấp hơn ~6–23/map; vì xếp U→D→Q nên D quyết định. Có khung: Q4 320 vs dễ 317–318.
        opt.reserve = true;
        opt.horizon = 2;
        fprintf(stderr, "  auto: HARD (%s khung cặp ngày)\n", frames.empty() ? "không" : "có");
    }
    if (opt.reserve) {
        double mean = 0; for (int x : daySteps) mean += x; mean /= D;
        vector<vector<uint8_t>> R(D);  // ô đường đặt trước cho ngày ngắn d
        if (cm.terrByDay.size() != (size_t)D) cm.terrByDay.assign(D, {});
        // đường của khung đánh dấu trước: ngày ngắn ngay trước khung (chuỗi 3 ngày ngắn) sẽ tránh chúng
        for (auto& fr : frames) { R[fr.a] = fr.RA; R[fr.b] = fr.RB; }
        for (int d = D - 1; d >= max(1, fromDay); d--) {
            if (daySteps[d] >= opt.w.shortFrac * mean) continue;
            if (inPair[d]) continue;
            vector<uint8_t> st(NC, 0);
            if (d + 1 < D && !R[d + 1].empty())  // ngày d+1 cũng ngắn: tránh đường của nó (coi như tắc)
                for (int c = 0; c < NC; c++) if (R[d + 1][c]) st[c] = 2;
            Tables tr; buildTables(tr, st, opt.threads);
            vector<vector<int>> terr;
            if (cache.ok && (int)cache.terrByDay[d].size() == cm.NP) terr = cache.terrByDay[d];
            else { terr = partitionSpots(tr, cm.NP, opt.seed * 131 + d, opt.terrMs); dirty = true; }
            cacheByDay[d] = terr;
            R[d].assign(NC, 0);
            int nroad = 0;
            for (auto& v : terr)
                for (size_t i = 0; i + 1 < v.size(); i++) {
                    const SrcTab& sx = tr.src[0][v[i]];
                    for (int x = nodeCell[v[i + 1]]; x != nodeCell[v[i]] && x >= 0; x = sx.pred[x])
                        if (cellT[x] == ROAD && !R[d][x]) { R[d][x] = 1; nroad++; }
                }
            cm.terrByDay[d] = terr;
            fprintf(stderr, "  reserve day %d (S=%d): %d road cells\n", d + 1, daySteps[d], nroad);
        }
        cm.banByDay.assign(D, {});
        for (int x = 0; x < D; x++)
            for (int d = x + 1; d <= x + 2 && d < D; d++)
                if (!R[d].empty()) {
                    if (cm.banByDay[x].empty()) cm.banByDay[x].assign(NC, 0);
                    uint8_t pv = d == x + 1 ? opt.banPen : opt.banPenFar;
                    for (int c = 0; c < NC; c++) if (R[d][c]) cm.banByDay[x][c] = max(cm.banByDay[x][c], pv);
                }
        // ngày ngắn được dùng đường của chính nó
        for (int x = 0; x < D; x++) if (!cm.banByDay[x].empty() && !R[x].empty())
            for (int c = 0; c < NC; c++) if (R[x][c] && !(x + 1 < D && !R[x + 1].empty() && R[x + 1][c])) cm.banByDay[x][c] = 0;
        for (auto& fr : frames)  // ngày a của cặp được dùng toàn bộ đường của nó (đã tính trong pair study)
            if (!cm.banByDay[fr.a].empty())
                for (int c = 0; c < NC; c++) if (fr.RA[c]) cm.banByDay[fr.a][c] = 0;
        for (int x = 0; x < D; x++) {
            int nb = 0; for (auto v : cm.banByDay[x]) nb += v > 0;
            if (nb) fprintf(stderr, "  ban day %d: %d road cells\n", x + 1, nb);
        }
    }

    if (dirty) saveCache(opt.cacheFile, cm.NP, cm.terr, cacheByDay);
    return cm;
}

// Nhìn trước của lần planDay gần nhất (chế độ day ghi ra dòng "look"): L = số ngày sau d mà beam đã lập,
// D/Q cộng dồn ngày d..d+L của nút beam tốt nhất. L = 0: chỉ ngày d.
static int g_lookL = 0, g_lookD = 0, g_lookQ = 0;
// Ghi bài sớm (chế độ day): planDay gọi khi đã có một kế hoạch hợp lệ cho ngày d, trước khi beam/tìm thêm xong.
// Client hết giờ thì dùng file mới nhất thay vì mất cả ngày (máy chậm/quá tải).
static function<void(const MState&)> g_anytime;
// Lập kế hoạch đúng một ngày d từ trạng thái root bằng beam cuốn chiếu (chỉ chốt ngày d).
static MState planDay(const Common& cm, const MState& root, int d, const RunOpt& opt, double budget, bool& okOut) {
    okOut = true;
    g_lookL = 0;
    auto dayT0 = chrono::steady_clock::now();
    auto elapsed = [&]() { return chrono::duration<double, milli>(chrono::steady_clock::now() - dayT0).count(); };
    if (opt.rbeam <= 1) {
        auto ch = expandState(cm, root, d, opt, budget, 1, 0);
        if (ch.empty()) { okOut = false; return root; }
        g_lookD = ch[0].Dsum - root.Dsum; g_lookQ = ch[0].Qsum - root.Qsum;
        return std::move(ch[0]);
    }
    // ---------- beam cuốn chiếu: chỉ chốt ngày d
    int depth = opt.rdepth;
    {
        double mean = 0; for (int x : daySteps) mean += x; mean /= D;
        for (int k = d + 1; k <= d + 3 && k < D; k++) if (daySteps[k] < opt.w.shortFrac * mean) depth = max(depth, opt.rdepthShort);
    }
    int L = min(depth, D - 1 - d);
    vector<MState> quick;
    if (L == 0 && g_anytime && budget > 2000) {  // ngày cuối: một kế hoạch nhanh để có bài sớm
        quick = expandState(cm, root, d, opt, 250.0, 1, 77);
        if (!quick.empty()) g_anytime(quick[0]);
    }
    double p1ms = L == 0 ? budget - 300.0 - elapsed() : budget * opt.p1;
    vector<MState> roots;
    bool mix = g_hShort == 3 && L > 0 && opt.horizon < 2 && nextIsShort(d, g_hFrac);
    if (mix) {
        roots = expandState(cm, root, d, opt, p1ms * 0.5, opt.rcands, 0);
        RunOpt o2 = opt; o2.horizon = 2;
        auto more = expandState(cm, root, d, o2, p1ms * 0.5, opt.rcands, 300);
        for (auto& m : more) {
            bool dup = false;
            for (auto& r : roots) if (r.sig == m.sig) dup = true;
            if (!dup) roots.push_back(std::move(m));
        }
    } else roots = expandState(cm, root, d, opt, p1ms, opt.rcands, 0);
    for (auto& q : quick) roots.push_back(std::move(q));  // ngày cuối: bài nhanh cũng là một ứng viên
    if (roots.empty()) { okOut = false; return root; }
    if (g_anytime && L > 0) {
        int bk = 0;
        for (int i = 1; i < (int)roots.size(); i++) if (roots[i].key > roots[bk].key) bk = i;
        g_lookL = 0; g_lookD = roots[bk].Dsum - root.Dsum; g_lookQ = roots[bk].Qsum - root.Qsum;
        g_anytime(roots[bk]);
    }
    // phần vượt mức cố định của mỗi lần mở rộng (dựng bảng, mô phỏng): đo được thì trừ khi chia ngân sách
    // Lượt gốc vượt giờ phần lớn là chi phí một lần (dựng bảng, máy bận): chặn 200 ms, nếu không máy ít luồng/quá tải
    // tính per < 50 rồi bỏ beam và trả bài ở ~45% ngân sách. Vòng beam vẫn tự tăng ovh nếu từng lần mở rộng vượt giờ.
    double ovh = min(200.0, max(0.0, elapsed() - p1ms));
    // ít ứng viên khác biệt -> sinh thêm bằng seed khác
    for (int extra = 1; L > 0 && (int)roots.size() < 2 && extra <= 2; extra++) {
        double left = budget - elapsed();
        if (left < budget * 0.45 + ovh) break;
        auto more = expandState(cm, root, d, opt, budget * 0.2, opt.rcands, 500 + extra);
        for (auto& m : more) {
            bool dup = false;
            for (auto& r : roots) if (r.sig == m.sig) dup = true;
            if (!dup) roots.push_back(std::move(m));
        }
    }
    int bestRoot = 0;
    if (L == 0) for (int i = 1; i < (int)roots.size(); i++) if (roots[i].key > roots[bestRoot].key) bestRoot = i;
    string info;
    // Mọi gốc trùng nhau: beam không có gì để chọn, trước đây trả về ngay và bỏ không ~35% ngân sách.
    // Dùng nốt thời gian cho một lần tìm nữa (salt khác) rồi lấy gốc có key tốt nhất, không chạy beam.
    bool single = false;
    if (L > 0 && roots.size() < 2) {
        single = true;
        double left = budget - elapsed() - 300.0 - ovh;
        if (left > 500.0) {
            auto more = expandState(cm, root, d, opt, left, opt.rcands, 700);
            for (auto& m : more) {
                bool dup = false;
                for (auto& r : roots) if (r.sig == m.sig) dup = true;
                if (!dup) roots.push_back(std::move(m));
            }
            for (int i = 1; i < (int)roots.size(); i++) if (roots[i].key > roots[bestRoot].key) bestRoot = i;
            info += " single+" + to_string((int)roots.size() - 1);
        }
    }
    DayPlan nextWarm; vector<DayPlan> nextCarry; bool haveNext = false;
    if (getenv("ROOT_DEBUG")) for (size_t i = 0; i < roots.size(); i++) {
        fprintf(stderr, "  root %zu: serv %d fuel", i, roots[i].dayS.back());
        for (int p : cm.pIds) fprintf(stderr, " %d", roots[i].ag[p].fuel);
        fprintf(stderr, "\n");
    }
    if (L > 0 && roots.size() > 1 && !single) {
        struct Node { MState st; int root; int d1; };
        vector<Node> nodes;
        vector<pair<DayPlan, vector<DayPlan>>> d1plans;  // kế hoạch ngày d+1 đã tối ưu ở tầng 1
        for (int i = 0; i < (int)roots.size(); i++) nodes.push_back({roots[i], i, -1});
        int expansions = roots.size() + max(0, L - 1) * opt.rbeam;
        for (int lv = 1; lv <= L; lv++) {
            vector<Node> next;
            for (size_t ni = 0; ni < nodes.size(); ni++) {
                double left = budget - elapsed() - 150.0;
                double per = left / max(1, expansions) - ovh;
                if (per < 50) break;
                expansions--;
                double t0 = elapsed();
                auto ch = expandState(cm, nodes[ni].st, d + lv, opt, per, opt.rkeep, 1000 + lv * 97 + (g_crn ? 0 : ni));
                ovh = max(ovh, elapsed() - t0 - per);
                for (auto& c : ch) {
                    int d1 = nodes[ni].d1;
                    if (lv == 1) { d1plans.push_back({c.lastPlan, c.carry}); d1 = d1plans.size() - 1; }
                    next.push_back({std::move(c), nodes[ni].root, d1});
                }
            }
            if (next.empty()) break;
            { double rb = opt.rootBonus; auto kf = [&](const Node& x) { return x.st.key + rb * roots[x.root].dayS.back(); };
              sort(next.begin(), next.end(), [&](const Node& x, const Node& y) { return kf(x) > kf(y); }); }
            if ((int)next.size() > opt.rbeam) next.resize(opt.rbeam);
            nodes = std::move(next);
            g_lookL = lv;
            info += " L" + to_string(lv) + ":" + to_string((int)nodes[0].st.Dsum) + "/" + to_string((int)nodes[0].st.Qsum);
        }
        bestRoot = nodes[0].root;
        if (g_lookL > 0) { g_lookD = nodes[0].st.Dsum - root.Dsum; g_lookQ = nodes[0].st.Qsum - root.Qsum; }
        if (nodes[0].d1 >= 0) { nextWarm = d1plans[nodes[0].d1].first; nextCarry = d1plans[nodes[0].d1].second; haveNext = true; }
    }
    MState chosen = std::move(roots[bestRoot]);
    if (g_lookL == 0) { g_lookD = chosen.Dsum - root.Dsum; g_lookQ = chosen.Qsum - root.Qsum; }
    if (haveNext && opt.reuse) {  // kế hoạch ngày d+1 từ beam làm warm start cho hôm sau
        chosen.carry.clear();
        chosen.carry.push_back(nextWarm);
        for (auto& x : nextCarry) chosen.carry.push_back(x);
    }
    if (opt.verbose) {
        fprintf(stderr, "  [%.1fs/%.0fs] day %d S=%3d brands %2d serv %3d  cum %d/%d  root %d/%zu%s fuel:", elapsed() / 1000, budget / 1000, d + 1, daySteps[d],
                chosen.dayB.back(), chosen.dayS.back(), chosen.Dsum, chosen.Qsum, bestRoot, roots.size(), info.c_str());
        for (int p : cm.pIds) fprintf(stderr, " %d", chosen.ag[p].fuel);
        fprintf(stderr, "\n");
    }
    return chosen;
}

static MatchResult runMatch(const vector<int>& kinds, const RunOpt& opt0) {
    MatchResult res;
    res.kinds = kinds;
    RunOpt opt = opt0;
    Common cm = setupCommon(kinds, opt);
    if (cm.NP == 0) { res.ok = false; res.err = "no patrol"; return res; }

    MState init;
    init.ag.resize(NA);
    for (int i = 0; i < NA; i++) init.ag[i] = {kinds[i], agentStart[i], FUEL};
    vector<MState> beam{init};
    int lastDay = opt.stopAfter > 0 ? min(D, opt.stopAfter) : D;
    int B = max(1, opt.beam), M = max(1, opt.beam > 1 ? opt.cands : 1);

    for (int d = 0; d < lastDay; d++) {
        if (pastDeadline()) { res.ok = false; res.err = "deadline"; return res; }
        auto dayT0 = chrono::steady_clock::now();
        auto elapsed = [&]() { return chrono::duration<double, milli>(chrono::steady_clock::now() - dayT0).count(); };
        double budget = opt.contest ? (daySecs[d] - opt.margin) * 1000.0 : opt.dayMs;
        if (opt.rbeam > 1) {
            bool ok = true;
            MState chosen = planDay(cm, beam[0], d, opt, budget, ok);
            if (!ok) { res.ok = false; res.err = "day " + to_string(d + 1) + ": no valid candidate"; return res; }
            beam.clear();
            beam.push_back(std::move(chosen));
            continue;
        }
        // ---------- beam thường (B=1 là chạy cuốn chiếu đơn; B>1 là beam cả trận — KHÔNG hợp lệ khi thi)
        vector<MState> children;
        for (size_t bi = 0; bi < beam.size(); bi++) {
            auto ch = expandState(cm, beam[bi], d, opt, budget / beam.size(), M, bi);
            for (auto& c : ch) children.push_back(std::move(c));
        }
        if (children.empty()) { res.ok = false; res.err = "day " + to_string(d + 1) + ": no valid candidate"; return res; }
        sort(children.begin(), children.end(), [](const MState& x, const MState& y) { return x.key > y.key; });
        beam.clear();
        vector<uint64_t> seen;
        for (auto& ch : children) {
            if ((int)beam.size() >= B) break;
            if (find(seen.begin(), seen.end(), ch.sig) != seen.end()) continue;
            seen.push_back(ch.sig);
            beam.push_back(std::move(ch));
        }
        if (opt.verbose) {
            fprintf(stderr, "  [%.1fs/%.0fs %lldk it] day %d S=%3d beam:", elapsed() / 1000, budget / 1000, (long long)g_iters.exchange(0) / 1000, d + 1, daySteps[d]);
            for (auto& x : beam) fprintf(stderr, " [%d/%d last %d/%d next~%d]", x.Dsum, x.Qsum, x.dayB.back(), x.dayS.back(), x.predNext);
            fprintf(stderr, "\n");
        }
    }
    MState* best = &beam[0];
    for (auto& x : beam) {
        int a1 = x.matchB.count(), a2 = best->matchB.count();
        if (a1 > a2 || (a1 == a2 && (x.Dsum > best->Dsum || (x.Dsum == best->Dsum && x.Qsum > best->Qsum)))) best = &x;
    }
    res.distinct = best->matchB.count();
    res.D = best->Dsum; res.Q = best->Qsum;
    res.dayB = best->dayB; res.dayS = best->dayS;
    res.cmds = best->cmds;
    return res;
}

// ============================================================ IO
static void writePlan(const char* path, const MatchResult& r) {
    ofstream out(path);
    out << "kinds";
    for (int k : r.kinds) out << " " << k;
    out << "\n";
    out << "score " << r.distinct << " " << r.D << " " << r.Q << "\n";
    for (size_t d = 0; d < r.cmds.size(); d++) {
        out << "day " << d + 1 << "\n";
        for (auto& c : r.cmds[d]) {
            for (size_t i = 0; i < c.size(); i++) out << (i ? " " : "") << c[i];
            out << "\n";
        }
    }
}
static MatchResult checkPlan(const char* path) {
    ifstream in(path);
    string tok;
    MatchResult r;
    vector<int> kinds(NA);
    in >> tok;  // kinds
    for (int i = 0; i < NA; i++) in >> kinds[i];
    string line;
    getline(in, line);
    vector<vector<vector<int>>> days;
    while (getline(in, line)) {
        if (line.rfind("day", 0) == 0) { days.push_back({}); continue; }
        if (line.rfind("score", 0) == 0 || line.empty()) continue;
        istringstream ls(line);
        vector<int> c; int x;
        while (ls >> x) c.push_back(x);
        days.back().push_back(c);
    }
    vector<AState> ag(NA);
    for (int i = 0; i < NA; i++) ag[i] = {kinds[i], agentStart[i], FUEL};
    vector<int> s1, s2;
    Mask mb;
    for (int d = 0; d < (int)days.size(); d++) {
        auto st = statusFrom(d >= 1 ? &s1 : nullptr, d >= 2 ? &s2 : nullptr);
        if (getenv("DUMP_STATUS")) {
            ofstream f(string(getenv("DUMP_STATUS")) + "_day" + to_string(d + 1) + ".txt");
            for (int p2 = 0; p2 < NC; p2++) f << (int)st[p2] << (p2 + 1 < NC ? ' ' : '\n');
            for (auto& a2 : ag) f << a2.kind << " " << a2.pos << " " << a2.fuel << "\n";
        }
        SimOut so = simDay(ag, days[d], st, daySteps[d]);
        if (!so.ok) { r.ok = false; r.err = "day " + to_string(d + 1) + ": " + so.err; return r; }
        int b = so.brandMask.count();
        r.D += b; r.Q += so.servings; mb |= so.brandMask;
        r.dayB.push_back(b); r.dayS.push_back(so.servings); r.dayMask.push_back(so.brandMask);
        ag = so.end; s2 = s1; s1 = so.stay;
    }
    r.distinct = mb.count();
    return r;
}

// ============================================================ chế độ theo ngày (thi nhiều đội)
// File trạng thái (do client thi ghi mỗi ngày):
//   day <d>                     0-based, ngày cần lập kế hoạch
//   kinds <k0> <k1> ...
//   agent <pos> <fuel>          mỗi xe một dòng, theo thứ tự xe
//   brands <b...>               id loại GỐC đã phục vụ trong trận (có thể rỗng)
//   traffic <n>                 n dòng "<pos> <status 0/1/2>" (máy chủ trả cho hôm nay)
//   stay1 <n>                   n dòng "<pos> <count>": lượt đứng trên ô đường của RIÊNG đội mình ngày d-1
//   stay2 <n>                   như trên cho ngày d-2
struct DayInput {
    int d = -1;
    vector<int> kinds, pos, fuel, brands;
    vector<pair<int, int>> traffic, stay1, stay2;
};
static DayInput readDayInput(const char* path) {
    DayInput in;
    ifstream f(path);
    if (!f) { fprintf(stderr, "cannot open state %s\n", path); exit(1); }
    string line;
    auto readPairs = [&](int n, vector<pair<int, int>>& out) {
        for (int i = 0; i < n && getline(f, line); i++) {
            istringstream ls(line); int a, b;
            if (ls >> a >> b) out.push_back({a, b}); else i--;  // bỏ qua dòng trống
        }
    };
    while (getline(f, line)) {
        istringstream ls(line);
        string tag;
        if (!(ls >> tag)) continue;
        int x;
        if (tag == "day") ls >> in.d;
        else if (tag == "kinds") while (ls >> x) in.kinds.push_back(x);
        else if (tag == "agent") { int p, fu; ls >> p >> fu; in.pos.push_back(p); in.fuel.push_back(fu); }
        else if (tag == "brands") while (ls >> x) in.brands.push_back(x);
        else if (tag == "traffic") { int n = 0; ls >> n; readPairs(n, in.traffic); }
        else if (tag == "stay1") { int n = 0; ls >> n; readPairs(n, in.stay1); }
        else if (tag == "stay2") { int n = 0; ls >> n; readPairs(n, in.stay2); }
    }
    if (in.d < 0 || in.d >= D) { fprintf(stderr, "state: bad day %d\n", in.d); exit(1); }
    if ((int)in.kinds.size() != NA || (int)in.pos.size() != NA) { fprintf(stderr, "state: need %d kinds/agents\n", NA); exit(1); }
    for (int p : in.pos) if (p < 0 || p >= NC || cellT[p] == POND) { fprintf(stderr, "state: bad agent pos %d\n", p); exit(1); }
    return in;
}
// Ước lượng lượt đứng mỗi ngày của đội khác trên từng ô đường: trạng thái máy chủ cho biết khoảng của tổng
// (mình + đội khác, 1–2 ngày), trừ phần của mình. Khoảng "thông" lấy cận dưới (đa số ô đường vắng),
// "đông" lấy giữa khoảng, "tắc" lấy cận dưới.
static void estimateOthers(int d, const vector<uint8_t>& st, const vector<int>& s1, const vector<int>& s2) {
    OTHER.clear();
    if (PLAYERS <= 1 || d < 1) return;
    OTHER.assign(NC, 0);
    int nd = min(d, 2), bp = BUSY * PLAYERS, jp = JAM * PLAYERS;
    for (int p = 0; p < NC; p++) {
        if (cellT[p] != ROAD) continue;
        int own = s1[p] + (d >= 2 ? s2[p] : 0), b = st[p], v;
        if (b == 0) v = own;
        else if (b == 1) { int lo = max(bp, own), hi = jp - 1; v = lo <= hi ? (lo + hi) / 2 : own; }
        else v = max(jp, own);
        OTHER[p] = (v - own + nd / 2) / nd;
    }
}
// File warm: kế hoạch các ngày sau từ lần gọi trước, để khởi động tìm kiếm (chỉ dùng khi trạng thái khớp dự đoán).
static void writeDayPlanCells(ostream& f, const DayPlan& P) {
    f << "plan " << P.R.size() << " " << P.Q.size() << "\n";
    for (auto& R : P.R) { f << R.size(); for (int v : R) f << " " << v; f << "\n"; }
    for (auto& Q : P.Q) { f << Q.size(); for (auto& s : Q) f << " " << nodeCell[s.node] << " " << s.leave; f << "\n"; }
}
static bool readDayPlanCells(istream& f, DayPlan& P, int NP, int NR) {
    string tag; size_t np, nr;
    if (!(f >> tag >> np >> nr) || tag != "plan" || (int)np != NP || (int)nr != NR) return false;
    P.R.assign(np, {}); P.Q.assign(nr, {});
    for (auto& R : P.R) {
        size_t n; f >> n; if (!f || n > (size_t)MAXROUTE) return false;
        for (size_t i = 0; i < n; i++) { int v; f >> v; if (v >= NS || v < -NR) return false; R.push_back((int16_t)v); }
    }
    for (auto& Q : P.Q) {
        size_t n; f >> n; if (!f || n > (size_t)MAXST) return false;
        for (size_t i = 0; i < n; i++) {
            int c, lv; f >> c >> lv;
            if (c < 0 || c >= NC) return false;
            if (cellNode[c] >= 0) Q.push_back({(int16_t)cellNode[c], (int16_t)lv});
        }
    }
    return (bool)f;
}
static void saveWarm(const string& path, int d, const MState& ms, const Common& cm) {
    if (path.empty()) return;
    string tmp = path + ".tmp";
    {
        ofstream f(tmp);
        f << "hexwarm " << d << " " << NA << " " << cm.NP << " " << cm.NR << "\n";
        for (auto& a : ms.ag) f << a.pos << " " << a.fuel << "\n";
        f << ms.carry.size() << "\n";
        for (auto& P : ms.carry) writeDayPlanCells(f, P);
        writeDayPlanCells(f, ms.lastPlan);
        for (int i = 0; i < (int)ms.lastStart.pNode.size(); i++) f << nodeCell[ms.lastStart.pNode[i]] << " " << ms.lastStart.pFuel[i] << " ";
        for (int i = 0; i < (int)ms.lastStart.rNode.size(); i++) f << nodeCell[ms.lastStart.rNode[i]] << " ";
        f << "\n";
    }
    remove(path.c_str());
    rename(tmp.c_str(), path.c_str());
}
static bool loadWarm(const string& path, int d, MState& ms, const Common& cm) {
    if (path.empty()) return false;
    ifstream f(path);
    if (!f) return false;
    string tag; int wd, na, np, nr;
    if (!(f >> tag >> wd >> na >> np >> nr) || tag != "hexwarm" || wd != d - 1 || na != NA || np != cm.NP || nr != cm.NR) return false;
    for (int i = 0; i < NA; i++) {
        int p, fu; f >> p >> fu;
        if (!f || p != ms.ag[i].pos || (ms.ag[i].kind == 0 && fu != ms.ag[i].fuel)) return false;  // máy chủ khác dự đoán
    }
    size_t nc; f >> nc;
    if (!f || nc > 8) return false;
    vector<DayPlan> carry(nc);
    for (auto& P : carry) if (!readDayPlanCells(f, P, np, nr)) return false;
    DayPlan last;
    if (!readDayPlanCells(f, last, np, nr)) return false;
    DayStart ls;
    for (int i = 0; i < np; i++) { int c, fu; f >> c >> fu; if (!f || c < 0 || c >= NC || cellNode[c] < 0) return false; ls.pNode.push_back(cellNode[c]); ls.pFuel.push_back(fu); }
    for (int i = 0; i < nr; i++) { int c; f >> c; if (!f || c < 0 || c >= NC || cellNode[c] < 0) return false; ls.rNode.push_back(cellNode[c]); }
    ms.carry = carry; ms.lastPlan = last; ms.lastStart = ls; ms.hasLast = true;
    return true;
}

static string arg(int argc, char** argv, const string& key, const string& def) {
    for (int i = 1; i + 1 < argc; i++) if (argv[i] == key) return argv[i + 1];
    return def;
}
static vector<int> parseKinds(const string& s) {
    vector<int> k; string x; stringstream ss(s);
    while (getline(ss, x, ',')) k.push_back(stoi(x));
    return k;
}

int main(int argc, char** argv) {
    if (argc < 3) { fprintf(stderr, "usage: hexudon kinds|solve|check problem.txt ...\n"); return 1; }
    string mode = argv[1];
    auto progT0 = chrono::steady_clock::now();
    readProblem(argv[2]);
    DayInput din;
    if (mode == "day") {
        if (argc < 5) { fprintf(stderr, "usage: hexudon day problem.txt state.txt out.txt [--budget-ms N] [--warm f] [--cache f]\n"); return 1; }
        din = readDayInput(argv[3]);
        extraNodeCells = din.pos;
    }
    pickNodes();
    int hw = thread::hardware_concurrency();
    RunOpt opt;
    opt.dayMs = stod(arg(argc, argv, "--day-ms", mode == "kinds" ? "300" : "3000"));
    opt.threads = stoi(arg(argc, argv, "--threads", to_string(hw)));
    opt.horizon = stoi(arg(argc, argv, "--horizon", "2"));
    opt.seed = stoull(arg(argc, argv, "--seed", "1"));
    opt.w.rescue = stod(arg(argc, argv, "--w-rescue", "120"));
    opt.w.look = stod(arg(argc, argv, "--w-look", "0.85"));
    opt.predTraffic = stoi(arg(argc, argv, "--pred-traffic", "1"));
    opt.w.ruinPct = stoi(arg(argc, argv, "--ruin", "7"));
    opt.w.cover = stod(arg(argc, argv, "--w-cover", "0"));
    opt.w.road = stod(arg(argc, argv, "--w-road", "0"));
    opt.w.shortFrac = stod(arg(argc, argv, "--short-frac", "0.85"));
    opt.stopAfter = stoi(arg(argc, argv, "--days", "0"));
    opt.beam = stoi(arg(argc, argv, "--beam", "1"));
    opt.cands = stoi(arg(argc, argv, "--cands", "3"));
    opt.contest = stoi(arg(argc, argv, "--contest", "0"));
    opt.margin = stod(arg(argc, argv, "--margin", "5"));
    opt.rbeam = stoi(arg(argc, argv, "--rbeam", "1"));
    opt.rcands = stoi(arg(argc, argv, "--rcands", "6"));
    opt.rdepth = stoi(arg(argc, argv, "--rdepth", "2"));
    opt.rkeep = stoi(arg(argc, argv, "--rkeep", "2"));
    opt.p1 = stod(arg(argc, argv, "--p1", "0.45"));
    opt.reuse = stoi(arg(argc, argv, "--reuse", "1"));
    opt.terrSeed = stoi(arg(argc, argv, "--terr", "1"));
    opt.rdepthShort = stoi(arg(argc, argv, "--rdepth-short", "3"));
    opt.reserve = stoi(arg(argc, argv, "--reserve", "0"));
    opt.banPen = stoi(arg(argc, argv, "--ban-pen", "6"));
    opt.pairFile = arg(argc, argv, "--pair", "");
    opt.banPenFar = stoi(arg(argc, argv, "--ban-pen-far", "3"));
    opt.fuelBefore = stod(arg(argc, argv, "--fuel-before", "0.05"));
    opt.w.spotEnd = stod(arg(argc, argv, "--w-spotend", "0.8"));
    opt.w.nextServ = stod(arg(argc, argv, "--w-next", "0"));
    opt.w.fuelShort = stod(arg(argc, argv, "--w-fuelshort", "0"));
    opt.w.clonePct = max(0, min(9, stoi(arg(argc, argv, "--clone", "0"))));
    opt.w.reopt = stoi(arg(argc, argv, "--reopt", "0"));
    opt.w.reoptIt = stoi(arg(argc, argv, "--reopt-it", "1500"));
    opt.w.reoptMode = stoi(arg(argc, argv, "--reopt-mode", "0"));
    opt.recomb = stoi(arg(argc, argv, "--recomb", "0"));
    opt.opSeed = stoi(arg(argc, argv, "--opseed", "0"));
    g_fuelAlloc = stoi(arg(argc, argv, "--fuel-alloc", "0"));
    g_rounds = stoi(arg(argc, argv, "--rounds", "1"));
    g_hShort = stoi(arg(argc, argv, "--hshort", "0"));
    g_crn = stoi(arg(argc, argv, "--crn", "0"));
    g_hFrac = stod(arg(argc, argv, "--hshort-frac", "0.85"));
    g_rescueFrac = stod(arg(argc, argv, "--rescue-frac", "1"));
    g_fuelShort = stod(arg(argc, argv, "--fuel-short", "0"));
    g_tourLS = stoi(arg(argc, argv, "--tourls", "0"));
    Search::g_tourLen = stoi(arg(argc, argv, "--tourlen", "3"));
    Search::g_tourMs = stod(arg(argc, argv, "--tourms", "0"));
    opt.rootBonus = stod(arg(argc, argv, "--root-bonus", "0"));  // chọn gốc: thêm a * suất ngày hôm nay vào khóa beam nhìn trước
    opt.w.segdp = stoi(arg(argc, argv, "--segdp", "0"));
    opt.w.rdv = stoi(arg(argc, argv, "--rdv", "0"));
    opt.w.refpl = stoi(arg(argc, argv, "--refpl", "0"));
    opt.w.brandRelax = stod(arg(argc, argv, "--brand-relax", "0"));
    opt.w.brandLow = stod(arg(argc, argv, "--brand-low", "2"));
    opt.w.fuelKeep = stod(arg(argc, argv, "--w-fuel", "0.004"));
    { long f = 0; for (int c = 0; c < NC; c++) f += fuelCost(c); g_fuelRate = NC ? (double)f / NC : 1.5; }
    opt.outer = stoi(arg(argc, argv, "--outer", "3"));
    opt.autoMode = stoi(arg(argc, argv, "--auto", "0"));
    opt.coverFrac = stod(arg(argc, argv, "--cover-frac", "0.75"));
    opt.coverMs = stod(arg(argc, argv, "--cover-ms", "400"));
    opt.hardBusy = stoi(arg(argc, argv, "--hard-busy", "2"));
    opt.polishMs = stod(arg(argc, argv, "--polish", "0"));
    opt.cacheFile = arg(argc, argv, "--cache", "");
    opt.terrMs = stod(arg(argc, argv, "--terr-ms", "1500"));
    fprintf(stderr, "map %dx%d spots %d brands %d agents %d fuel %d days %d nodes %d thr %d/%d\n", H, W, NS, NBR, NA, FUEL, D, K, BUSY, JAM);

    if (mode == "pairs") {
        // hexudon pairs problem.txt --kinds ...: in các cặp ngày ngắn liền nhau cần khung pair_study (chỉ số 0-based)
        //   "pair <a> <b> <deadline> <P>": file khung cần có trước đầu ngày <deadline> (đặt trước đường từ 2 ngày trước a);
        //   lệnh máy B: pair_study problem.txt <P> <a> <b> <giây> 1 <file>
        vector<int> kinds = parseKinds(arg(argc, argv, "--kinds", ""));
        int P = 0; for (int k : kinds) P += k == 0;
        if ((int)kinds.size() != NA || P == 0) { fprintf(stderr, "pairs: need --kinds with %d values\n", NA); return 1; }
        int found = 0;
        for (int d = 1; d < D;) {
            if (!isShort(d, opt)) { d++; continue; }
            int e = d; while (e + 1 < D && isShort(e + 1, opt)) e++;
            if (e > d) {  // chuỗi ngày ngắn d..e: chia thành các cặp không chồng nhau; chuỗi lẻ bỏ ra ngày nhiều bước nhất
                int len = e - d + 1, skip = -1;
                if (len % 2 == 1) {
                    for (int k = d; k <= e; k += 2)  // ngày bỏ ra phải ở vị trí chẵn để phần còn lại ghép cặp được
                        if (skip < 0 || daySteps[k] > daySteps[skip]) skip = k;
                }
                for (int k = d; k <= e;) {
                    if (k == skip) { k++; continue; }
                    printf("pair %d %d %d %d\n", k, k + 1, max(0, k - 2), P);
                    found++;
                    k += 2;
                }
            }
            d = e + 1;
        }
        if (!found) printf("none\n");
        return 0;
    }
    if (mode == "prep") {
        // hexudon prep problem.txt --kinds 0,0,1,0,0 --cache f [--auto 1] [--terr-ms 1500]: chỉ dựng cache phân vùng
        // (gọi trong cửa sổ chọn xe, sau khi đã chọn đội hình), in "auto HARD|easy".
        vector<int> kinds = parseKinds(arg(argc, argv, "--kinds", ""));
        if ((int)kinds.size() != NA) { fprintf(stderr, "prep: need --kinds with %d values\n", NA); return 1; }
        Common cm = setupCommon(kinds, opt, 0);
        printf("prep %s reserve %d horizon %d\n", cm.NP ? "ok" : "no-patrol", (int)opt.reserve, opt.horizon);
        return cm.NP ? 0 : 2;
    }
    if (mode == "day") {
        // hexudon day problem.txt state.txt out.txt --budget-ms 24000 --threads 8 [--auto 1] [--cache f] [--warm f] [cờ beam]
        // Ghi out.txt: "kinds ...", "score <loại hôm nay> <phần hôm nay>", "look L D Q", NA dòng lệnh, "stay p:c p:c ..."
        // (lượt đứng trên ô đường của đội mình hôm nay: đưa vào stay1 của ngày mai). Lỗi -> mã thoát khác 0, không ghi file.
        double budgetMs = stod(arg(argc, argv, "--budget-ms", "24000"));
        string warmFile = arg(argc, argv, "--warm", "");
        opt.verbose = true;
        {   // --pair-wait f: khung cặp ngày ngắn do máy B gửi sang; có file (hợp lệ) thì nạp ở lần gọi này
            string pw = arg(argc, argv, "--pair-wait", "");
            stringstream list(pw); string f, have;
            while (getline(list, f, ',')) { ifstream t(f); if (!f.empty() && t) have += (have.empty() ? "" : ",") + f; }
            if (!have.empty()) opt.pairFile = have;
        }
        int d = din.d;
        vector<int> s1(NC, 0), s2(NC, 0);
        for (auto [p, c] : din.stay1) if (p >= 0 && p < NC) s1[p] = c;
        for (auto [p, c] : din.stay2) if (p >= 0 && p < NC) s2[p] = c;
        vector<uint8_t> st(NC, 0);
        for (auto [p, s] : din.traffic) if (p >= 0 && p < NC && cellT[p] == ROAD) st[p] = (uint8_t)max(0, min(2, s));
        if (d == 0) st.assign(NC, 0);
        estimateOthers(d, st, s1, s2);
        {   // chưa có cache phân vùng: giới hạn thời gian chia vùng để còn thời gian lập kế hoạch
            int nShort = 0; for (int k = max(1, d); k < D; k++) nShort += isShort(k, opt);
            int np = 0; for (int k : din.kinds) np += k == 0;
            if (!loadCache(opt.cacheFile, np).ok) opt.terrMs = min(opt.terrMs, budgetMs * 0.2 / (1 + nShort));
        }
        Common cm = setupCommon(din.kinds, opt, d);
        if (cm.NP == 0) { fprintf(stderr, "no patrol\n"); return 2; }
        MState root;
        root.ag.resize(NA);
        for (int i = 0; i < NA; i++) root.ag[i] = {din.kinds[i], din.pos[i], din.kinds[i] == 0 ? din.fuel[i] : FUEL};
        root.stay1 = s1; root.stay2 = s2;
        root.stOverride = st;
        for (int b : din.brands) {
            auto it = lower_bound(brandIds.begin(), brandIds.end(), b);
            if (it != brandIds.end() && *it == b) root.matchB.set(it - brandIds.begin());
        }
        bool warm = loadWarm(warmFile, d, root, cm);
        double used = chrono::duration<double, milli>(chrono::steady_clock::now() - progT0).count();
        double planMs = max(300.0, budgetMs - used - 400.0);
        fprintf(stderr, "day %d: setup %.0f ms, plan %.0f ms, warm %d, others %s\n", d + 1, used, planMs, (int)warm, OTHER.empty() ? "no" : "est");
        // ghi file bài (tạm rồi đổi tên), chỉ khi mô phỏng chính xác hợp lệ
        string outPath = argv[4];
        auto writeOut = [&](const MState& m) {
            if (m.cmds.empty()) return false;
            SimOut so = simDay(root.ag, m.cmds.back(), st, daySteps[d]);
            if (!so.ok) return false;
            string tmp = outPath + ".tmp";
            {
                ofstream out(tmp);
                out << "kinds";
                for (int k : din.kinds) out << " " << k;
                out << "\nscore " << so.brandMask.count() << " " << so.servings << "\n";
                out << "look " << g_lookL << " " << g_lookD << " " << g_lookQ << "\n";
                for (auto& c : m.cmds.back()) {
                    for (size_t i = 0; i < c.size(); i++) out << (i ? " " : "") << c[i];
                    out << "\n";
                }
                out << "stay";
                for (int p = 0; p < NC; p++) if (so.stay[p] > 0) out << " " << p << ":" << so.stay[p];
                out << "\n";
            }
            remove(outPath.c_str());
            rename(tmp.c_str(), outPath.c_str());
            return true;
        };
        g_anytime = [&](const MState& m) {
            if (writeOut(m)) fprintf(stderr, "  anytime %.1fs: brands %d serv %d\n",
                                     chrono::duration<double, milli>(chrono::steady_clock::now() - progT0).count() / 1000,
                                     m.dayB.empty() ? -1 : m.dayB.back(), m.dayS.empty() ? -1 : m.dayS.back());
        };
        bool ok = true;
        MState chosen = planDay(cm, root, d, opt, planMs, ok);
        g_anytime = nullptr;
        if (!ok || chosen.cmds.empty()) { fprintf(stderr, "day %d: no valid plan\n", d + 1); return 3; }
        SimOut so = simDay(root.ag, chosen.cmds.back(), st, daySteps[d]);  // kiểm tra lại bằng mô phỏng chính xác
        if (!so.ok) { fprintf(stderr, "day %d: plan invalid: %s\n", d + 1, so.err.c_str()); return 4; }
        saveWarm(warmFile, d, chosen, cm);
        writeOut(chosen);
        fprintf(stderr, "day %d: brands %d servings %d, total %.0f ms\n", d + 1, so.brandMask.count(), so.servings,
                chrono::duration<double, milli>(chrono::steady_clock::now() - progT0).count());
        printf("ok %d %d\n", so.brandMask.count(), so.servings);
        fprintf(stderr, "tourls %d gain %d rej %d; ", (int)g_tourAcc, (int)Search::g_tourGain, (int)Search::g_tourRej);
        fprintf(stderr, "recomb %d; reopt stats: give %lld fullrecv %lld before %lld after %lld better %lld allbrands %lld\n", (int)g_recomb, (long long)g_rd[0], (long long)g_rd[1], (long long)g_rd[2], (long long)g_rd[3], (long long)g_rd[4], (long long)g_rd[5]);
        return 0;
    }
    if (mode == "check") {
        MatchResult r = checkPlan(argv[3]);
        if (!r.ok) { printf("INVALID %s\n", r.err.c_str()); return 1; }
        printf("distinct %d  D %d  Q %d\n", r.distinct, r.D, r.Q);
        for (size_t d = 0; d < r.dayB.size(); d++) {
            printf("  day %zu (S=%d): %d types, %d servings", d + 1, daySteps[d], r.dayB[d], r.dayS[d]);
            if (r.dayB[d] < NBR) {
                printf("  missed spots:");
                for (int s2 = 0; s2 < NS; s2++) if (!r.dayMask[d].test(spotBrand[s2])) printf(" #%d(r%d,c%d)", s2, spotPos[s2] / W, spotPos[s2] % W);
            }
            printf("\n");
        }
        return 0;
    }
    if (mode == "kinds" || mode == "pick") {
        // pick: như kinds nhưng tự chia ngân sách --budget-ms cho mọi lượt mô phỏng và in dòng "best k0,k1,..."
        int maxRef = stoi(arg(argc, argv, "--maxref", "2"));
        int reps = stoi(arg(argc, argv, "--reps", mode == "pick" ? "2" : "1"));
        vector<vector<int>> cands;
        for (int mask = 0; mask < (1 << NA); mask++) {
            int c = __builtin_popcount(mask);
            if (c > maxRef || c >= NA) continue;
            vector<int> k(NA, 0);
            for (int i = 0; i < NA; i++) if (mask >> i & 1) k[i] = 1;
            cands.push_back(k);
        }
        struct Job { int c, rep; };
        vector<Job> jobs;  // theo lượt trước: mọi đội hình đều có lượt 1 trước khi tới lượt 2
        for (int r = 0; r < reps; r++) for (size_t c = 0; c < cands.size(); c++) jobs.push_back({(int)c, r});
        double jobMs = 0;  // pick: thời gian ước tính một trận; trận không kịp xong thì không bắt đầu
        if (mode == "pick") {
            double budgetMs = stod(arg(argc, argv, "--budget-ms", "20000"));
            g_deadline = progT0 + chrono::milliseconds((long long)max(500.0, budgetMs - 300.0));
            g_hasDeadline = true;
            double used = chrono::duration<double, milli>(chrono::steady_clock::now() - progT0).count();
            int rounds = (jobs.size() + max(1, opt.threads) - 1) / max(1, opt.threads);
            double perMatch = max(200.0, (budgetMs - used - 500.0) / max(1, rounds));
            opt.terrMs = min(1500.0, 0.15 * perMatch);
            opt.dayMs = max(20.0, (perMatch * 0.8 - opt.terrMs) / D);
            opt.rbeam = 1; opt.beam = 1; opt.reserve = false; opt.autoMode = 0; opt.cacheFile = "";
            jobMs = 0.7 * perMatch;
            fprintf(stderr, "pick: %zu jobs, %d rounds, %.0f ms/match, day %.0f ms\n", jobs.size(), rounds, perMatch, opt.dayMs);
        }
        vector<MatchResult> out(jobs.size());
        vector<char> done(jobs.size(), 0);
        atomic<int> next(0);
        int T = opt.threads;
        vector<thread> th;
        for (int t = 0; t < T; t++)
            th.emplace_back([&]() {
                for (;;) {
                    if (pastDeadline()) break;
                    if (jobMs > 0 && chrono::steady_clock::now() + chrono::milliseconds((long long)jobMs) > g_deadline) break;
                    int j = next++;
                    if (j >= (int)jobs.size()) break;
                    RunOpt o = opt; o.threads = 1; o.seed = opt.seed + jobs[j].rep * 17;
                    out[j] = runMatch(cands[jobs[j].c], o);
                    done[j] = 1;
                }
            });
        for (auto& x : th) x.join();
        // gộp theo cấu hình: lấy tốt nhất qua các lần lặp
        vector<int> order;
        vector<MatchResult> bestPer(cands.size());
        vector<double> meanU(cands.size(), 0), meanD(cands.size(), 0), meanQ(cands.size(), 0);
        vector<int> cnt(cands.size(), 0);
        for (size_t j = 0; j < jobs.size(); j++) {
            int c = jobs[j].c;
            if (!done[j] || out[j].err == "deadline") continue;  // lượt chưa chạy xong: không tính
            if (out[j].better(bestPer[c]) || bestPer[c].kinds.empty()) bestPer[c] = out[j];
            cnt[c]++;
            if (!out[j].ok) continue;  // lượt lỗi tính 0 điểm
            meanU[c] += out[j].distinct; meanD[c] += out[j].D; meanQ[c] += out[j].Q;
        }
        for (size_t c = 0; c < cands.size(); c++) if (cnt[c]) { meanU[c] /= cnt[c]; meanD[c] /= cnt[c]; meanQ[c] /= cnt[c]; }
        for (size_t c = 0; c < cands.size(); c++) order.push_back(c);
        sort(order.begin(), order.end(), [&](int a, int b) {  // đúng thứ tự xếp hạng: loại toàn trận, D, Q
            if ((cnt[a] > 0) != (cnt[b] > 0)) return cnt[a] > 0;  // đội hình chưa có lượt nào xếp cuối
            if (fabs(meanU[a] - meanU[b]) > 1e-9) return meanU[a] > meanU[b];
            if (fabs(meanD[a] - meanD[b]) > 1e-9) return meanD[a] > meanD[b];
            return meanQ[a] > meanQ[b];
        });
        printf("rank  kinds       ok distinct  bestD bestQ  (mean D/Q over %d reps) <- xếp theo trung bình\n", reps);
        for (size_t oi = 0; oi < order.size(); oi++) {
            int c = order[oi];
            auto& r = bestPer[c];
            string ks;
            for (int k : cands[c]) ks += to_string(k);
            printf("%4d  %-10s  %d  %3d     %4d %4d   (%.1f / %.1f) %s\n", (int)oi + 1, ks.c_str(), r.ok, r.distinct, r.D, r.Q,
                   meanD[c], meanQ[c], r.ok ? "" : r.err.c_str());
        }
        if (!order.empty()) {
            printf("best ");
            for (int i = 0; i < NA; i++) printf("%s%d", i ? "," : "", cands[order[0]][i]);
            printf("\n");
        }
        return 0;
    }
    if (mode == "bench") {
        vector<int> kinds = parseKinds(arg(argc, argv, "--kinds", "1,0,0,0,0"));
        int reps = stoi(arg(argc, argv, "--reps", to_string(opt.threads)));
        vector<MatchResult> out(reps);
        atomic<int> next(0);
        vector<thread> th;
        for (int t = 0; t < opt.threads; t++)
            th.emplace_back([&]() {
                for (;;) {
                    int j = next++;
                    if (j >= reps) break;
                    RunOpt o = opt; o.threads = 1; o.seed = opt.seed + j * 7777;
                    out[j] = runMatch(kinds, o);
                }
            });
        for (auto& x : th) x.join();
        double mD = 0, mQ = 0; int bD = 0, bQ = 0, bad = 0;
        for (auto& r : out) {
            if (!r.ok) { bad++; continue; }
            mD += r.D; mQ += r.Q;
            if (r.D > bD || (r.D == bD && r.Q > bQ)) { bD = r.D; bQ = r.Q; }
        }
        int n = reps - bad;
        printf("bench reps %d invalid %d  mean D %.2f Q %.1f  best %d/%d  | D:", reps, bad, mD / max(1, n), mQ / max(1, n), bD, bQ);
        for (auto& r : out) printf(" %d", r.D);
        printf("\n");
        return 0;
    }
    if (mode == "solve") {
        vector<int> kinds;
        string ks = arg(argc, argv, "--kinds", "");
        if (ks.empty()) { kinds.assign(NA, 0); kinds[0] = 1; }
        else kinds = parseKinds(ks);
        int restarts = stoi(arg(argc, argv, "--restarts", "1"));
        opt.verbose = true;
        MatchResult best;
        for (int r = 0; r < restarts; r++) {
            RunOpt o = opt; o.seed = opt.seed + r * 101;
            fprintf(stderr, "restart %d seed %llu\n", r, (unsigned long long)o.seed);
            MatchResult m = runMatch(kinds, o);
            fprintf(stderr, "  => ok %d distinct %d D %d Q %d %s\n", m.ok, m.distinct, m.D, m.Q, m.err.c_str());
            if (best.kinds.empty() || m.better(best)) best = m;
        }
        writePlan(argv[3], best);
        printf("best: distinct %d D %d Q %d\n", best.distinct, best.D, best.Q);
        return 0;
    }
    return 1;
}
