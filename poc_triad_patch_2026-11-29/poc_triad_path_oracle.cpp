#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <queue>
#include <utility>
#include <vector>

using Clock = std::chrono::steady_clock;

namespace {

constexpr int kDx[4] = {1, -1, 0, 0};
constexpr int kDy[4] = {0, 0, 1, -1};

inline int pack_xyz(int x, int y, int z, int width, int height) {
  return x + (y + z * height) * width;
}

inline int pack_state(int pos, int dir, int prev_z, int parity) {
  return (((pos * 4 + dir) * 2 + prev_z) * 2 + parity);
}

int count_kinks_xyz(const std::vector<int>& path, int width, int height) {
  if (path.size() <= 3) return 0;
  // Direction codes: 0=X, 1=Y, 2=Z
  auto dir_of = [&](int p0, int p1) -> int {
    const int x0 = p0 % width;
    const int q0 = p0 / width;
    const int y0 = q0 % height;
    const int z0 = q0 / height;

    const int x1 = p1 % width;
    const int q1 = p1 / width;
    const int y1 = q1 % height;
    const int z1 = q1 / height;

    if (x0 != x1) return 0;
    if (y0 != y1) return 1;
    (void)z0;
    (void)z1;
    return 2;
  };

  std::vector<int> runs;
  runs.reserve(path.size());
  for (size_t i = 0; i + 1 < path.size(); ++i) {
    const int d = dir_of(path[i], path[i + 1]);
    if (runs.empty() || runs.back() != d) {
      runs.push_back(d);
    }
  }
  int kinks = 0;
  for (size_t i = 1; i + 1 < runs.size(); ++i) {
    if (runs[i] == 2 && runs[i - 1] != runs[i + 1]) {
      ++kinks;
    }
  }
  return kinks;
}

struct SearchWorkspace {
  std::vector<uint32_t> blocked_stamp;
  std::vector<uint32_t> state_stamp;
  std::vector<uint32_t> dist;
  std::vector<int32_t> parent;
  uint32_t cur_blocked_stamp = 1;
  uint32_t cur_state_stamp = 1;

  struct HeapItem {
    uint32_t f;
    uint32_t g;
    int32_t state;
    bool operator>(const HeapItem& o) const {
      return f != o.f ? f > o.f : g > o.g;
    }
  };
  std::vector<HeapItem> heap_buf;

  void ensure_grid(int width, int height) {
    const size_t xy_size = static_cast<size_t>(width) * height;
    const size_t total_states = xy_size * 2 * 16;
    if (blocked_stamp.size() < xy_size) {
      blocked_stamp.assign(xy_size, 0);
      cur_blocked_stamp = 1;
    } else if (++cur_blocked_stamp == 0) {
      std::fill(blocked_stamp.begin(), blocked_stamp.end(), 0);
      cur_blocked_stamp = 1;
    }
    if (state_stamp.size() < total_states) {
      state_stamp.assign(total_states, 0);
      dist.assign(total_states, 0);
      parent.assign(total_states, -1);
      cur_state_stamp = 1;
    } else if (++cur_state_stamp == 0) {
      std::fill(state_stamp.begin(), state_stamp.end(), 0);
      cur_state_stamp = 1;
    }
  }
};

std::vector<int> find_min_turn_astar(
    SearchWorkspace& ws,
    int width,
    int height,
    const std::vector<std::pair<int, int>>& positions,
    const std::vector<int>& orientations,
    int control,
    int target) {
  const int cx = positions[control].first;
  const int cy = positions[control].second;
  const int tx = positions[target].first;
  const int ty = positions[target].second;
  const int start_pos = pack_xyz(cx, cy, 0, width, height);
  const int goal_pos = pack_xyz(tx, ty, 1, width, height);

  if (cx == tx && cy == ty) {
    return {start_pos, goal_pos};
  }

  const int start_axis = orientations[control] ? 0 : 1;  // 0: H(X), 1: V(Y)
  const int goal_axis = orientations[target] ? 1 : 0;    // 0: H(X), 1: V(Y)
  const uint32_t b_stamp = ws.cur_blocked_stamp;
  const uint32_t s_stamp = ws.cur_state_stamp;

  auto is_blocked = [&](int x, int y) -> bool {
    return ws.blocked_stamp[static_cast<size_t>(y) * width + x] == b_stamp;
  };

  auto heuristic = [&](int x, int y, int z) -> uint32_t {
    const uint32_t rem = static_cast<uint32_t>(std::abs(x - tx) + std::abs(y - ty) + (1 - z));
    return rem << 12;
  };

  // g = (steps << 12) | turns; consistent heuristic h = rem_manhattan << 12.
  ws.heap_buf.clear();
  std::priority_queue<SearchWorkspace::HeapItem,
                      std::vector<SearchWorkspace::HeapItem>,
                      std::greater<SearchWorkspace::HeapItem>>
      pq(std::greater<SearchWorkspace::HeapItem>{}, std::move(ws.heap_buf));

  for (int dir = 0; dir < 4; ++dir) {
    if (dir / 2 != start_axis) continue;
    const int nx = cx + kDx[dir];
    const int ny = cy + kDy[dir];
    if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;
    if (is_blocked(nx, ny)) continue;
    const int npos = pack_xyz(nx, ny, 0, width, height);
    const int st = pack_state(npos, dir, 0, 0);
    const uint32_t g = 1u << 12;
    const uint32_t f = g + heuristic(nx, ny, 0);
    ws.state_stamp[st] = s_stamp;
    ws.dist[st] = g;
    ws.parent[st] = -1;
    pq.push({f, g, st});
  }

  uint32_t best_goal_g = UINT32_MAX;
  int best_prev_state = -1;

  while (!pq.empty()) {
    const auto [cur_f, cur_g, cur_state] = pq.top();
    pq.pop();
    if (cur_f > best_goal_g) break;
    if (cur_g > ws.dist[cur_state]) continue;

    const int parity = cur_state & 1;
    const int prev_z = (cur_state >> 1) & 1;
    const int dir = (cur_state >> 2) & 3;
    const int pos = cur_state >> 4;
    const int x = pos % width;
    const int q = pos / width;
    const int y = q % height;
    const int z = q / height;

    // XY moves
    for (int ndir = 0; ndir < 4; ++ndir) {
      const int nx = x + kDx[ndir];
      const int ny = y + kDy[ndir];
      if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;

      const bool is_turn = (ndir != dir);
      const int nparity = parity ^ ((prev_z && (ndir / 2 != dir / 2)) ? 1 : 0);
      const uint32_t ng = cur_g + (1u << 12) + (is_turn ? 1u : 0u);

      if (nx == tx && ny == ty && z == 1) {
        if (ndir / 2 == goal_axis && nparity == 1 && ng < best_goal_g) {
          best_goal_g = ng;
          best_prev_state = cur_state;
        }
        continue;
      }

      if (is_blocked(nx, ny)) continue;
      const int npos = pack_xyz(nx, ny, z, width, height);
      const int nst = pack_state(npos, ndir, 0, nparity);
      if (ws.state_stamp[nst] != s_stamp || ng < ws.dist[nst]) {
        ws.state_stamp[nst] = s_stamp;
        ws.dist[nst] = ng;
        ws.parent[nst] = cur_state;
        pq.push({ng + heuristic(nx, ny, z), ng, nst});
      }
    }

    // Z move
    if (!prev_z) {
      const int nz = 1 - z;
      if (!is_blocked(x, y)) {
        const int npos = pack_xyz(x, y, nz, width, height);
        const uint32_t ng = cur_g + (1u << 12);
        const int nst = pack_state(npos, dir, 1, parity);
        if (ws.state_stamp[nst] != s_stamp || ng < ws.dist[nst]) {
          ws.state_stamp[nst] = s_stamp;
          ws.dist[nst] = ng;
          ws.parent[nst] = cur_state;
          pq.push({ng + heuristic(x, y, nz), ng, nst});
        }
      }
    }
  }

  // Reclaim heap buffer capacity for next call.
  struct ExposedPQ : std::priority_queue<SearchWorkspace::HeapItem,
                                         std::vector<SearchWorkspace::HeapItem>,
                                         std::greater<SearchWorkspace::HeapItem>> {
    using std::priority_queue<SearchWorkspace::HeapItem,
                              std::vector<SearchWorkspace::HeapItem>,
                              std::greater<SearchWorkspace::HeapItem>>::c;
  };
  ws.heap_buf = std::move(static_cast<ExposedPQ&>(pq).c);

  if (best_prev_state == -1) {
    return {};
  }

  std::vector<int> path;
  path.reserve((best_goal_g >> 12) + 2);
  path.push_back(goal_pos);
  int st = best_prev_state;
  while (st >= 0) {
    path.push_back(st >> 4);
    st = ws.parent[st];
  }
  path.push_back(start_pos);
  std::reverse(path.begin(), path.end());
  return path;
}

}  // namespace

int main() {
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);

  SearchWorkspace ws;
  std::vector<std::pair<int, int>> positions;
  std::vector<int> orientations;
  std::vector<std::pair<int, int>> blocked;

  int width, height, n, control, target, blocked_count;
  while (std::cin >> width >> height >> n >> control >> target >> blocked_count) {
    if (width < 1 || height < 1 || n < 2 || control < 0 || target < 0 ||
        control >= n || target >= n || control == target || blocked_count < 0) {
      return 2;
    }

    positions.clear();
    orientations.clear();
    positions.reserve(n);
    orientations.reserve(n);
    for (int q = 0; q < n; ++q) {
      int x, y, orientation;
      if (!(std::cin >> x >> y >> orientation) || x < 0 || y < 0 ||
          x >= width || y >= height || (orientation != 0 && orientation != 1)) {
        return 2;
      }
      positions.emplace_back(x, y);
      orientations.push_back(orientation);
    }

    blocked.clear();
    blocked.reserve(blocked_count);
    for (int i = 0; i < blocked_count; ++i) {
      int x, y;
      if (!(std::cin >> x >> y) || x < 0 || y < 0 || x >= width || y >= height) {
        return 2;
      }
      blocked.emplace_back(x, y);
    }

    const auto setup_start = Clock::now();
    ws.ensure_grid(width, height);
    const uint32_t b_stamp = ws.cur_blocked_stamp;
    for (int q = 0; q < n; ++q) {
      if (q == control || q == target) continue;
      const auto [qx, qy] = positions[q];
      ws.blocked_stamp[static_cast<size_t>(qy) * width + qx] = b_stamp;
    }
    for (const auto& [bx, by] : blocked) {
      if ((bx == positions[control].first && by == positions[control].second) ||
          (bx == positions[target].first && by == positions[target].second)) {
        continue;
      }
      ws.blocked_stamp[static_cast<size_t>(by) * width + bx] = b_stamp;
    }
    const auto setup_end = Clock::now();

    const auto search_start = Clock::now();
    const auto path = find_min_turn_astar(
        ws, width, height, positions, orientations, control, target);
    const auto search_end = Clock::now();

    const auto setup_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
                              setup_end - setup_start)
                              .count();
    const auto search_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
                               search_end - search_start)
                               .count();
    const int kinks = count_kinks_xyz(path, width, height);

    std::cout << path.size() << ' ' << kinks << ' '
              << setup_ns << ' ' << search_ns << '\n';
    for (const int pos : path) {
      const int x = pos % width;
      const int q = pos / width;
      const int y = q % height;
      const int z = q / height;
      std::cout << x << ' ' << y << ' ' << z << '\n';
    }
    std::cout << std::flush;
  }
}
