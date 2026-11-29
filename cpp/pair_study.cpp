// Tối ưu chung 2 ngày ngắn liền nhau a, b để kiểm tra có phủ đủ mọi loại ở cả 2 ngày được không, và xuất "khung"
// (phân vùng và các ô đường cần giữ thông) cho solver chính.
// Giả định lạc quan: xe xuất phát ở vị trí tuỳ ý và bỏ qua xăng (START=<file> để dùng vị trí và xăng thật của từng xe).
// Ngày a: mọi đường thông thoáng (trừ ô ngày a chủ động tránh). Ngày b: ô đường ngày a đi qua 1 bước thành "đông",
// từ 2 bước trở lên thành "tắc".
// Build: bash build.sh
// Chạy:  ./pair_study <problem.txt> <P> <a> <b> [seconds] [chain] [out_file]   (P xe tuần tra, a và b là chỉ số ngày từ 0)
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <mutex>
#include <numeric>
#include <queue>
#include <random>
#include <thread>
#include <vector>
#include <string>
using namespace std;
static int H, W, NC, NS, P;
static vector<int> cellT, spotPos, daySteps;
static vector<array<int, 6>> nbr;
static const int DY[6] = {-1, -1, 0, 1, 1, 0}, DXE[6] = {0, 1, 1, 1, 0, -1}, DXO[6] = {-1, 0, 1, 0, -1, -1};

struct Dist { vector<vector<int>> d, f; vector<vector<int>> pred; vector<vector<int>> sd, sf, spred; };
// START=<file>: mỗi dòng "<ô> <xăng>" cho từng xe tuần tra (theo thứ tự xe) ở đầu ngày a. Rỗng: xuất phát tự do
// tại spot đầu lộ trình và không xét xăng riêng từng xe.
static vector<int> START_CELL, START_FUEL;
static int FUELCAP = 0;
// FUELCAP > 0: tổng xăng 2 ngày của mỗi xe phải <= FUELCAP (xe đầy bình đầu ngày a), trừ EXEMPT1 xe vượt nhiều nhất
// (EXEMPT1 = số xe tiếp tế: mỗi xe tiếp tế chờ ở điểm cuối ngày a của một xe để tiếp xăng qua đêm).
static int EXEMPT1 = 0;
// cost[c] = số bước khi rời ô c
static void allPairs(const vector<int>& cost, Dist& out) {
    out.d.assign(NS, vector<int>(NS)); out.f.assign(NS, vector<int>(NS, 0)); out.pred.assign(NS, vector<int>(NC, -1));
    vector<int> dist(NC);
    for (int s = 0; s < NS; s++) {
        fill(dist.begin(), dist.end(), 1 << 29);
        auto& pr = out.pred[s];
        priority_queue<pair<int, int>, vector<pair<int, int>>, greater<>> pq;
        dist[spotPos[s]] = 0; pq.push({0, spotPos[s]});
        while (!pq.empty()) {
            auto [k, u] = pq.top(); pq.pop();
            if (k != dist[u]) continue;
            for (int dd = 0; dd < 6; dd++) {
                int v = nbr[u][dd]; if (v < 0) continue;
                int nv = k + cost[u];
                if (nv < dist[v]) { dist[v] = nv; pr[v] = u; pq.push({nv, v}); }
            }
        }
        for (int t = 0; t < NS; t++) out.d[s][t] = dist[spotPos[t]];
        if (out.f.empty()) out.f.assign(NS, vector<int>(NS, 0));
        for (int t = 0; t < NS; t++) {
            int fu = 0;
            for (int x = spotPos[t]; x != spotPos[s];) { int y = pr[x]; fu += cellT[y] == 0 ? 1 : 2; x = y; }
            out.f[s][t] = fu;
        }
    }
}
static void startDists(const vector<int>& cost, Dist& out) {
    int n = START_CELL.size();
    out.sd.assign(n, vector<int>(NS, 1 << 29)); out.sf.assign(n, vector<int>(NS, 1 << 29)); out.spred.assign(n, vector<int>(NC, -1));
    vector<int> dist(NC);
    for (int c = 0; c < n; c++) {
        fill(dist.begin(), dist.end(), 1 << 29);
        auto& pr = out.spred[c];
        int src = START_CELL[c];
        priority_queue<pair<int, int>, vector<pair<int, int>>, greater<>> pq;
        dist[src] = 0; pq.push({0, src});
        while (!pq.empty()) {
            auto [k, u] = pq.top(); pq.pop();
            if (k != dist[u]) continue;
            for (int dd = 0; dd < 6; dd++) {
                int v = nbr[u][dd]; if (v < 0) continue;
                int nv = k + cost[u];
                if (nv < dist[v]) { dist[v] = nv; pr[v] = u; pq.push({nv, v}); }
            }
        }
        for (int t = 0; t < NS; t++) {
            out.sd[c][t] = dist[spotPos[t]];
            int fu = 0;
            for (int x = spotPos[t]; x != src && pr[x] >= 0;) { int y = pr[x]; fu += cellT[y] == 0 ? 1 : 2; x = y; }
            out.sf[c][t] = fu;
        }
    }
}
struct Part { vector<int> perm, cuts; };
static bool CHAIN = true;
// độ dài ngày b khi xe k phải xuất phát tại spot cuối của lộ trình ngày a của chính nó
static int maxLenChained(const Part& A, const Part& B, const Dist& DB, int* total) {
    vector<int> endA;
    int b = 0;
    for (int c = 0; c <= (int)A.cuts.size(); c++) { int e = c < (int)A.cuts.size() ? A.cuts[c] : NS; endA.push_back(A.perm[e - 1]); b = e; }
    int mx = 0, tot = 0; b = 0;
    for (int c = 0; c <= (int)B.cuts.size(); c++) {
        int e = c < (int)B.cuts.size() ? B.cuts[c] : NS, t = 0;
        int prev = endA[c];
        for (int i = b; i < e; i++) { t += DB.d[prev][B.perm[i]]; prev = B.perm[i]; }
        mx = max(mx, t); tot += t; b = e;
    }
    if (total) *total = tot;
    return mx;
}
static int maxLen(const Part& p, const Dist& D, int* total, bool withStart = false) {
    int mx = 0, tot = 0, b = 0;
    for (int c = 0; c <= (int)p.cuts.size(); c++) {
        int e = c < (int)p.cuts.size() ? p.cuts[c] : NS, t = 0;
        if (withStart && c < (int)D.sd.size() && b < e) t += D.sd[c][p.perm[b]];
        for (int i = b; i + 1 < e; i++) t += D.d[p.perm[i]][p.perm[i + 1]];
        mx = max(mx, t); tot += t; b = e;
    }
    if (total) *total = tot;
    return mx;
}
// số bước "stay" trên từng ô đường do lộ trình ngày a (đi theo đường ngắn nhất)
static vector<int> roadStays(const Part& p, const Dist& D, const vector<int>& cost) {
    vector<int> st(NC, 0);
    int b = 0;
    for (int c = 0; c <= (int)p.cuts.size(); c++) {
        int e = c < (int)p.cuts.size() ? p.cuts[c] : NS;
        if (c < (int)D.spred.size() && b < e)
            for (int x = spotPos[p.perm[b]]; x != START_CELL[c] && D.spred[c][x] >= 0;) { int y = D.spred[c][x]; if (cellT[y] == 1) st[y] += cost[y]; x = y; }
        for (int i = b; i + 1 < e; i++) {
            int s = p.perm[i], x = spotPos[p.perm[i + 1]];
            while (x != spotPos[s]) { int y = D.pred[s][x]; if (cellT[y] == 1) st[y] += cost[y]; x = y; }
        }
        b = e;
    }
    return st;
}
// phần xăng vượt FUELCAP, cộng trên các xe (ngày a + ngày b nối tiếp)
static int fuelExcess(const Part& A, const Part& B, const Dist& DA, const Dist& DB) {
    if (FUELCAP <= 0 && START_FUEL.empty()) return 0;
    int ex = 0, b = 0;
    vector<int> fa, endA, over;
    for (int c = 0; c <= (int)A.cuts.size(); c++) {
        int e = c < (int)A.cuts.size() ? A.cuts[c] : NS, f = 0;
        if (c < (int)DA.sf.size() && b < e) f += DA.sf[c][A.perm[b]];
        for (int i = b; i + 1 < e; i++) f += DA.f[A.perm[i]][A.perm[i + 1]];
        fa.push_back(f); endA.push_back(A.perm[e - 1]); b = e;
    }
    b = 0;
    for (int c = 0; c <= (int)B.cuts.size(); c++) {
        int e = c < (int)B.cuts.size() ? B.cuts[c] : NS, f = 0, prev = endA[c];
        for (int i = b; i < e; i++) { f += DB.f[prev][B.perm[i]]; prev = B.perm[i]; }
        int cap = c < (int)START_FUEL.size() ? START_FUEL[c] : FUELCAP;
        int e1 = max(0, fa[c] + f - cap);
        ex += e1; over.push_back(e1); b = e;
    }
    sort(over.rbegin(), over.rend());
    for (int i = 0; i < EXEMPT1 && i < (int)over.size(); i++) ex -= over[i];
    return ex;
}
static void mutatePart(Part& p, mt19937_64& rng) {
    auto rnd = [&](int n) { return (int)(rng() % n); };
    int r = rnd(10);
    if (r < 5) { int i = rnd(NS), j = rnd(NS); if (i > j) swap(i, j); reverse(p.perm.begin() + i, p.perm.begin() + j + 1); }
    else if (r < 8) { int i = rnd(NS); int v = p.perm[i]; p.perm.erase(p.perm.begin() + i); p.perm.insert(p.perm.begin() + rnd(NS), v); }
    else if (P > 1) {
        int k = rnd(P - 1); int old = p.cuts[k]; p.cuts[k] += rnd(2) ? 1 : -1;
        for (int c = 0; c < P - 1; c++) if (p.cuts[c] <= (c ? p.cuts[c - 1] : 0) || p.cuts[c] >= NS) { p.cuts[k] = old; break; }
    }
}

int main(int argc, char** argv) {
    ifstream in(argv[1]);
    P = atoi(argv[2]); int da = atoi(argv[3]), db = atoi(argv[4]);
    double secs = argc > 5 ? atof(argv[5]) : 60;
    CHAIN = argc > 6 ? atoi(argv[6]) : 1;
    if (getenv("FUELCAP")) FUELCAP = atoi(getenv("FUELCAP"));
    if (getenv("EXEMPT1")) EXEMPT1 = atoi(getenv("EXEMPT1"));
    in >> H >> W; NC = H * W; cellT.resize(NC);
    for (auto& c : cellT) in >> c;
    in >> NS; spotPos.resize(NS);
    for (int i = 0; i < NS; i++) { int b, s; in >> spotPos[i] >> b >> s; }
    int NA; in >> NA; for (int i = 0; i < NA; i++) { int x; in >> x; }
    int F, Dd; in >> F >> Dd; daySteps.resize(Dd); for (auto& x : daySteps) in >> x;
    int pl, busy, jam; in >> pl >> busy >> jam;
    nbr.resize(NC);
    for (int p = 0; p < NC; p++) {
        int y = p / W, x = p % W;
        for (int d = 0; d < 6; d++) {
            int ny = y + DY[d], nx = x + (y % 2 == 0 ? DXE[d] : DXO[d]);
            int q = (ny < 0 || ny >= H || nx < 0 || nx >= W) ? -1 : ny * W + nx;
            if (q >= 0 && cellT[q] == 3) q = -1;
            nbr[p][d] = q;
        }
    }
    if (getenv("START")) {
        ifstream sf(getenv("START"));
        int cell, fu;
        while (sf >> cell >> fu) { START_CELL.push_back(cell); START_FUEL.push_back(fu); }
        bool ok = (int)START_CELL.size() == P;
        for (int c : START_CELL) if (c < 0 || c >= NC || cellT[c] == 3) ok = false;
        if (!ok) { printf("START %s: cần %d dòng \"<ô> <xăng>\" hợp lệ, bỏ qua\n", getenv("START"), P); START_CELL.clear(); START_FUEL.clear(); }
        else printf("start: vị trí và xăng thật của %d xe tuần tra\n", P);
    }
    vector<int> roads; for (int c = 0; c < NC; c++) if (cellT[c] == 1) roads.push_back(c);
    int Sa = daySteps[da], Sb = daySteps[db];
    auto baseCost = [&](int c) { return cellT[c] == 0 ? 2 : cellT[c] == 2 ? 3 : 1; };
    printf("pair study: day %d (S=%d) + day %d (S=%d), P=%d, busy/jam %d/%d, %.0fs x %u threads\n", da + 1, Sa, db + 1, Sb, P, busy, jam, secs,
           thread::hardware_concurrency());
    mutex mu; double globalBest = 1e18; int gA = 0, gB = 0, gFx = 0;
    Part bestA, bestB; vector<uint8_t> bestAv; Dist bestDA, bestDB;
    const char* outPath = argc > 7 ? argv[7] : nullptr;
    auto work = [&](int tid) {
        // SEED (biến môi trường, mặc định 0): đổi seed để nhiều tiến trình/lần chạy không lặp cùng quỹ đạo SA
        uint64_t seedEnv = getenv("SEED") ? strtoull(getenv("SEED"), nullptr, 10) : 0;
        mt19937_64 rng(1234567ULL * (tid + 1) + 0x9E3779B97F4A7C15ULL * seedEnv);
        // trạng thái: partition ngày a, partition ngày b, tập ô ngày a tránh
        Part pa, pb;
        pa.perm.resize(NS); iota(pa.perm.begin(), pa.perm.end(), 0); shuffle(pa.perm.begin(), pa.perm.end(), rng);
        pb.perm = pa.perm; shuffle(pb.perm.begin(), pb.perm.end(), rng);
        for (int i = 1; i < P; i++) { pa.cuts.push_back(i * NS / P); pb.cuts.push_back(i * NS / P); }
        vector<uint8_t> avoid(NC, 0);
        // cache: DA/DB chỉ tính lại khi partition ngày a hoặc tập tránh đổi
        Dist DA, DB; vector<int> ca(NC), cb(NC);
        auto rebuild = [&](const Part& A, const vector<uint8_t>& av, Dist& oDA, Dist& oDB) {
            for (int c = 0; c < NC; c++) ca[c] = av[c] ? 4 : baseCost(c);
            allPairs(ca, oDA);
            if (!START_CELL.empty()) startDists(ca, oDA);
            vector<int> stays = roadStays(A, oDA, ca);
            for (int c = 0; c < NC; c++) cb[c] = cellT[c] != 1 ? baseCost(c) : (stays[c] >= jam ? 4 : stays[c] >= busy ? 2 : 1);
            allPairs(cb, oDB);
        };
        auto score = [&](const Part& A, const Part& B, const Dist& dA, const Dist& dB, int& mA, int& mB, int phase) {
            int ta, tb; mA = maxLen(A, dA, &ta, true); mB = CHAIN ? maxLenChained(A, B, dB, &tb) : maxLen(B, dB, &tb);
            if (phase == 0) return 1000.0 * mA + ta;            // chỉ ngày a
            if (phase == 1) return 1000.0 * mB + tb;            // chỉ ngày b
            return 1000.0 * (max(0, mA - Sa) + max(0, mB - Sb)) + 10.0 * max(mA - Sa, mB - Sb) + 0.01 * (ta + tb)
                   + 300.0 * fuelExcess(A, B, dA, dB);
        };
        rebuild(pa, avoid, DA, DB);
        int mA, mB;
        double phaseT[3] = {0.15, 0.15, 0.70};
        for (int phase = 0; phase < 3; phase++) {
            double cur = score(pa, pb, DA, DB, mA, mB, phase);
            auto t0 = chrono::steady_clock::now();
            for (long it = 0;; it++) {
                double fr = chrono::duration<double>(chrono::steady_clock::now() - t0).count() / (secs * phaseT[phase]);
                if (fr >= 1) break;
                double T = (phase == 2 ? 300.0 : 3000.0) * pow(0.01 / 300.0, fr);
                int r = (int)(rng() % 10);
                bool changeA = phase == 0 || (phase == 2 && r < 3);
                bool changeAv = phase == 2 && r >= 8;
                Part na = pa, nb2 = pb; vector<uint8_t> nav = avoid;
                if (changeA) mutatePart(na, rng);
                else if (changeAv) { int c = roads[rng() % roads.size()]; nav[c] ^= 1; }
                else mutatePart(nb2, rng);
                Dist nDA, nDB;
                const Dist *pA = &DA, *pB = &DB;
                if ((changeA && phase == 2) || changeAv) { rebuild(na, nav, nDA, nDB); pA = &nDA; pB = &nDB; }
                int a2, b2;
                double nv = score(na, nb2, *pA, *pB, a2, b2, phase);
                if (nv <= cur || exp((cur - nv) / T) > (rng() >> 11) * (1.0 / 9007199254740992.0)) {
                    pa = na; pb = nb2; avoid = nav; cur = nv; mA = a2; mB = b2;
                    if (pA != &DA) { DA = std::move(nDA); DB = std::move(nDB); }
                }
            }
            if (phase == 0) rebuild(pa, avoid, DA, DB);  // ngày b theo đường thật của ngày a
            if (phase == 2) {
                lock_guard<mutex> lk(mu);
                int fx = fuelExcess(pa, pb, DA, DB);
                double v = 1000.0 * (max(0, mA - Sa) + max(0, mB - Sb)) + 10.0 * max(mA - Sa, mB - Sb) + 300.0 * fx;
                printf("  thread %d: fuel excess %d\n", tid, fx);
                if (v < globalBest) { globalBest = v; gA = mA; gB = mB; gFx = fx; bestA = pa; bestB = pb; bestAv = avoid; bestDA = DA; bestDB = DB; }
                printf("  thread %d: day a %d, day b %d\n", tid, mA, mB);
            }
        }
    };
    vector<thread> th;
    int T = getenv("THREADS") ? atoi(getenv("THREADS")) : max(1u, thread::hardware_concurrency());  // mặc định: mọi luồng của máy
    for (int t = 0; t < T; t++) th.emplace_back(work, t);
    for (auto& x : th) x.join();
    if (outPath && !bestA.perm.empty()) {
        // lộ trình từng xe + các ô đường dùng (ngày a theo DA, ngày b nối tiếp từ spot cuối ngày a theo DB)
        auto segs = [&](const Part& p) {
            vector<vector<int>> out; int b = 0;
            for (int c = 0; c <= (int)p.cuts.size(); c++) { int e = c < (int)p.cuts.size() ? p.cuts[c] : NS; out.push_back(vector<int>(p.perm.begin() + b, p.perm.begin() + e)); b = e; }
            return out;
        };
        auto A = segs(bestA), B = segs(bestB);
        vector<uint8_t> RA(NC, 0), RB(NC, 0);
        auto walk = [&](const Dist& D, int s, int t, vector<uint8_t>& R) {
            int x = spotPos[t];
            while (x != spotPos[s]) { int y = D.pred[s][x]; if (cellT[y] == 1) R[y] = 1; x = y; }
        };
        for (auto& v : A) for (size_t i = 0; i + 1 < v.size(); i++) walk(bestDA, v[i], v[i + 1], RA);
        for (size_t k = 0; k < A.size() && k < bestDA.spred.size(); k++)
            for (int x = spotPos[A[k].front()]; x != START_CELL[k] && bestDA.spred[k][x] >= 0;) { int y = bestDA.spred[k][x]; if (cellT[y] == 1) RA[y] = 1; x = y; }
        for (size_t k = 0; k < B.size(); k++) {
            int prev = A[k].back();
            for (int x : B[k]) { if (x != prev) walk(bestDB, prev, x, RB); prev = x; }
        }
        string tmpPath = string(outPath) + ".tmp";  // ghi tạm rồi đổi tên: bên đọc không gặp file dở
        FILE* f = fopen(tmpPath.c_str(), "w");
        fprintf(f, "days %d %d\n", da, db);
        for (int part = 0; part < 2; part++) {
            auto& V = part ? B : A;
            fprintf(f, "%s %d\n", part ? "B" : "A", (int)V.size());
            for (auto& v : V) { fprintf(f, "%d", (int)v.size()); for (int x : v) fprintf(f, " %d", x); fprintf(f, "\n"); }
        }
        for (int part = 0; part < 2; part++) {
            auto& R = part ? RB : RA;
            int n = 0; for (auto x : R) n += x;
            fprintf(f, "%s %d", part ? "RB" : "RA", n);
            for (int c = 0; c < NC; c++) if (R[c]) fprintf(f, " %d", c);
            fprintf(f, "\n");
        }
        fclose(f);
        remove(outPath);
        rename(tmpPath.c_str(), outPath);
        printf("saved %s (roads A %d, B %d)\n", outPath, (int)count(RA.begin(), RA.end(), 1), (int)count(RB.begin(), RB.end(), 1));
    }
    // xăng là phạt mềm khi tìm kiếm; kết luận khả thi đòi không vượt xăng (khi có FUELCAP/START)
    printf("best: day %d needs %d steps (have %d), day %d needs %d steps (have %d), fuel excess %d: %s\n", da + 1, gA, Sa,
           db + 1, gB, Sb, gFx,
           (gA <= Sa && gB <= Sb && gFx == 0) ? "KHẢ THI (trong giả định lạc quan)" : "KHÔNG khả thi trong giả định lạc quan");
}
