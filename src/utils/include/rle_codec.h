#ifndef RLE_CODEC_H_
#define RLE_CODEC_H_

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace rle
{
constexpr std::size_t kFail = static_cast<std::size_t>(-1);

inline std::size_t minRun(int w) { return w == 1 ? 4 : (w == 2 ? 3 : 2); }

inline std::size_t maxEncodedSize(std::size_t n, int w)
{
  return n * w + n * w / 32 + 16;
}

namespace detail
{
inline std::uint32_t load(const unsigned char* p, int w)
{
  std::uint32_t v = p[0];
  if (w >= 2) v |= std::uint32_t(p[1]) << 8;
  if (w == 4) v |= std::uint32_t(p[2]) << 16 | std::uint32_t(p[3]) << 24;
  return v;
}

inline void store(unsigned char* p, std::uint32_t v, int w)
{
  p[0] = (unsigned char)(v & 0xffu);
  if (w >= 2) p[1] = (unsigned char)((v >> 8) & 0xffu);
  if (w == 4)
  {
    p[2] = (unsigned char)((v >> 16) & 0xffu);
    p[3] = (unsigned char)(v >> 24);
  }
}

inline std::uint32_t wordMask(int w)
{
  return w == 4 ? 0xffffffffu : ((std::uint32_t(1) << (8 * w)) - 1u);
}

struct Out
{
  unsigned char* p;
  std::size_t cap;
  std::size_t n = 0;
  bool ok = true;

  void put(unsigned char b)
  {
    if (n < cap)
      p[n++] = b;
    else
      ok = false;
  }
  void varint(std::uint64_t v)
  {
    while (v >= 0x80u)
    {
      put((unsigned char)(v | 0x80u));
      v >>= 7;
    }
    put((unsigned char)v);
  }
  void bytes(const unsigned char* src, std::size_t len)
  {
    if (n + len <= cap)
    {
      std::memcpy(p + n, src, len);
      n += len;
    }
    else
      ok = false;
  }
};
}  // namespace detail

inline std::size_t encode(const unsigned char* sym, std::size_t n, int w,
                          bool delta, unsigned char* out, std::size_t cap,
                          std::size_t* runs = nullptr)
{
  detail::Out o{out, cap};
  const std::uint32_t mask = detail::wordMask(w);
  const std::size_t min_run = minRun(w);
  std::size_t n_runs = 0;

  // value of symbol i after the delta stage
  auto value = [&](std::size_t i) -> std::uint32_t
  {
    const std::uint32_t v = detail::load(sym + i * w, w);
    if (!delta) return v;
    const std::uint32_t prev = i ? detail::load(sym + (i - 1) * w, w) : 0u;
    return (v - prev) & mask;
  };

  std::size_t lit_start = 0, lit_end = 0;
  auto flush = [&]()
  {
    const std::size_t len = lit_end - lit_start;
    if (len == 0) return;
    o.varint(std::uint64_t(len) << 1);
    if (!delta)
      o.bytes(sym + lit_start * w, len * w);
    else
    {
      unsigned char tmp[4];
      for (std::size_t i = lit_start; i < lit_end; ++i)
      {
        detail::store(tmp, value(i), w);
        o.bytes(tmp, w);
      }
    }
    lit_start = lit_end;
  };

  std::size_t i = 0;
  while (i < n && o.ok)
  {
    const std::uint32_t v = value(i);
    std::size_t j = i + 1;
    while (j < n && value(j) == v) ++j;  // maximal run [i, j)
    const std::size_t r = j - i;
    if (r >= min_run)
    {
      flush();
      o.varint((std::uint64_t(r) << 1) | 1u);
      unsigned char tmp[4];
      detail::store(tmp, v, w);
      o.bytes(tmp, w);
      ++n_runs;
      lit_start = lit_end = j;
    }
    else
      lit_end = j;
    i = j;
  }
  flush();
  if (runs) *runs = n_runs;
  return o.ok ? o.n : kFail;
}

inline bool decode(const unsigned char* in, std::size_t in_len, int w,
                   bool delta, std::size_t n, unsigned char* out)
{
  std::size_t pos = 0, done = 0;
  while (pos < in_len)
  {
    std::uint64_t h = 0;
    int shift = 0;
    for (;;)
    {
      if (pos >= in_len || shift > 56) return false;
      const unsigned char b = in[pos++];
      h |= std::uint64_t(b & 0x7fu) << shift;
      shift += 7;
      if (!(b & 0x80u)) break;
    }
    const std::uint64_t len = h >> 1;
    if (len == 0 || len > n - done) return false;
    if (h & 1u)
    {
      if (pos + w > in_len) return false;
      for (std::uint64_t k = 0; k < len; ++k)
        std::memcpy(out + (done + k) * w, in + pos, w);
      pos += w;
    }
    else
    {
      if (pos + len * w > in_len) return false;
      std::memcpy(out + done * w, in + pos, len * w);
      pos += len * w;
    }
    done += len;
  }
  if (done != n) return false;
  if (delta)
  {
    const std::uint32_t mask = detail::wordMask(w);
    std::uint32_t acc = 0;
    for (std::size_t i = 0; i < n; ++i)
    {
      acc = (acc + detail::load(out + i * w, w)) & mask;
      detail::store(out + i * w, acc, w);
    }
  }
  return true;
}

inline void packBits(const unsigned char* sym, std::size_t n, int sym_bytes,
                     int bits, unsigned char* out)
{
  std::uint64_t acc = 0;
  int pending = 0;
  for (std::size_t i = 0; i < n; ++i)
  {
    acc |= std::uint64_t(detail::load(sym + i * sym_bytes, sym_bytes))
           << pending;
    pending += bits;
    while (pending >= 8)
    {
      *out++ = (unsigned char)(acc & 0xffu);
      acc >>= 8;
      pending -= 8;
    }
  }
  if (pending > 0) *out++ = (unsigned char)(acc & 0xffu);
}
}  // namespace rle

#endif  // RLE_CODEC_H_