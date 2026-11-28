#pragma once
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <optional>
#include <string>
#include <vector>

namespace bench_telemetry {

struct ThermalZone {
 std::string zone, type;
 std::optional<long> temperature_millic;
};
struct Environment {
 long frequency_khz = -1;
 std::vector<ThermalZone> thermal_zones;
};

namespace detail {
inline std::optional<long> read_number(const std::filesystem::path& path) {
 std::ifstream input(path);
 long value = 0;
 if (!(input >> value)) return std::nullopt;
 input >> std::ws;
 if (!input.eof() || input.bad()) return std::nullopt;
 return value;
}

inline std::string quote(const std::string& value) {
 std::string output = "\"";
 constexpr char hex[] = "0123456789abcdef";
 for (unsigned char byte : value) {
  switch (byte) {
   case '"': output += "\\\""; break;
   case '\\': output += "\\\\"; break;
   case '\b': output += "\\b"; break;
   case '\f': output += "\\f"; break;
   case '\n': output += "\\n"; break;
   case '\r': output += "\\r"; break;
   case '\t': output += "\\t"; break;
   default:
    if (byte < 0x20) {
     output += "\\u00";
     output += hex[byte >> 4];
     output += hex[byte & 0x0f];
    } else {
     output += static_cast<char>(byte);
    }
  }
 }
 output += '"';
 return output;
}

inline std::string number(long value) {
 return value == -1 ? "null" : std::to_string(value);
}
} // namespace detail

// Discover metadata once so repeated samples only read numeric sysfs files.
class Probe {
 std::filesystem::path thermal_root_, frequency_path_;
 std::vector<ThermalZone> zones_;
public:
 explicit Probe(std::string sys_root = "/sys", unsigned cpu = 8)
     : thermal_root_(std::filesystem::path(sys_root) / "class/thermal"),
       frequency_path_(std::filesystem::path(sys_root) / "devices/system/cpu" /
                       ("cpu" + std::to_string(cpu)) / "cpufreq/scaling_cur_freq") {
  std::error_code error;
  std::filesystem::directory_iterator entry(thermal_root_, error), end;
  while (!error && entry != end) {
   const auto name = entry->path().filename().string();
   std::error_code type_error;
   if (name.rfind("thermal_zone", 0) == 0 && entry->is_directory(type_error)) {
    std::ifstream input(entry->path() / "type");
    std::string type;
    std::getline(input, type);
    zones_.push_back({name, type, std::nullopt});
   }
   entry.increment(error);
  }
  std::sort(zones_.begin(), zones_.end(), [](const ThermalZone& left, const ThermalZone& right) {
   return left.zone < right.zone;
  });
 }

 long read_frequency() const {
  const auto frequency = detail::read_number(frequency_path_);
  return frequency && *frequency > 0 ? *frequency : -1;
 }

 Environment read() const {
  Environment value{read_frequency(), zones_};
  for (auto& zone : value.thermal_zones) {
   zone.temperature_millic = detail::read_number(thermal_root_ / zone.zone / "temp");
   if (zone.temperature_millic && *zone.temperature_millic < -273150)
    zone.temperature_millic.reset();
  }
  return value;
 }
};

inline std::string json(const Environment& environment) {
 std::string output = "{\"frequency_khz\":" + detail::number(environment.frequency_khz) +
                      ",\"thermal_zones\":[";
 bool first = true;
 for (const auto& zone : environment.thermal_zones) {
  if (!first) output += ',';
  first = false;
  output += "{\"zone\":" + detail::quote(zone.zone) + ",\"type\":" + detail::quote(zone.type) +
            ",\"temperature_millic\":" +
            (zone.temperature_millic ? std::to_string(*zone.temperature_millic) : "null") + '}';
 }
 output += "]}";
 return output;
}

} // namespace bench_telemetry
