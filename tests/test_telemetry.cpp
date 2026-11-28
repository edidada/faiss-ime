#include "telemetry.h"
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

namespace fs = std::filesystem;

namespace {
void require(bool condition, const std::string& message) {
 if (!condition) throw std::runtime_error(message);
}

class Fixture {
 fs::path root_;
public:
 Fixture() {
  const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
  for (unsigned attempt = 0; attempt < 100; ++attempt) {
   const auto candidate = fs::temp_directory_path() /
       ("bench-telemetry-test-" + std::to_string(stamp) + "-" + std::to_string(attempt));
   if (fs::create_directory(candidate)) { root_ = candidate; return; }
  }
  throw std::runtime_error("cannot create unique telemetry fixture");
 }
 Fixture(const Fixture&) = delete;
 Fixture& operator=(const Fixture&) = delete;
 ~Fixture() { std::error_code error; fs::remove_all(root_, error); }
 std::string root() const { return root_.string(); }
 fs::path path(const std::string& relative) const { return root_ / relative; }
 void write(const std::string& relative, const std::string& value) const {
  const auto file = path(relative);
  fs::create_directories(file.parent_path());
  std::ofstream output(file, std::ios::binary);
  output << value;
  if (!output) throw std::runtime_error("cannot write telemetry fixture");
 }
 void zone(const std::string& name, const std::string& type, const std::string& temperature) const {
  write("class/thermal/" + name + "/type", type);
  write("class/thermal/" + name + "/temp", temperature);
 }
};

constexpr const char* frequency = "devices/system/cpu/cpu8/cpufreq/scaling_cur_freq";

void test_valid_readings_and_sorted_discovery() {
 Fixture fixture;
 fixture.write(frequency, "1600000\n");
 fixture.zone("thermal_zone9", "gpu\n", "51000\n");
 fixture.zone("thermal_zone1", "cpu\n", " 42000 \n");
 fixture.zone("thermal_zone10", "board\n", "35000\n");
 fixture.zone("unrelated", "ignored\n", "99999\n");
 fixture.write("class/thermal/thermal_zone_file", "not a directory");
 bench_telemetry::Probe probe(fixture.root());
 const auto first = probe.read();
 require(probe.read_frequency() == 1600000, "frequency-only observation");
 require(first.frequency_khz == 1600000, "read CPU 8 frequency in kHz");
 require(first.thermal_zones.size() == 3, "discover only thermal_zone directories");
 require(first.thermal_zones[0].zone == "thermal_zone1" &&
         first.thermal_zones[1].zone == "thermal_zone10" &&
         first.thermal_zones[2].zone == "thermal_zone9", "sort zone names lexically");
 require(first.thermal_zones[0].type == "cpu", "remove the sysfs type line ending");
 require(first.thermal_zones[0].temperature_millic == 42000 &&
         first.thermal_zones[1].temperature_millic == 35000 &&
         first.thermal_zones[2].temperature_millic == 51000, "read zone temperatures in millidegrees");

 fixture.write(frequency, "1200000\n");
 fixture.write("class/thermal/thermal_zone1/type", "changed\n");
 fixture.write("class/thermal/thermal_zone1/temp", "44000\n");
 fixture.zone("thermal_zone0", "late\n", "37000\n");
 const auto second = probe.read();
 require(second.frequency_khz == 1200000 && second.thermal_zones[0].temperature_millic == 44000,
         "refresh numeric values on every read");
 require(second.thermal_zones.size() == 3 && second.thermal_zones[0].zone == "thermal_zone1" &&
         second.thermal_zones[0].type == "cpu", "cache discovery and type at construction");
}

void test_missing_and_invalid_readings() {
 Fixture empty;
 const auto unavailable = bench_telemetry::Probe(empty.root()).read();
 require(unavailable.frequency_khz == -1 && unavailable.thermal_zones.empty(),
         "absent sysfs data is unavailable");

 Fixture fixture;
 fixture.zone("thermal_zone0", "soc\n", "50000\n");
 fs::create_directories(fixture.path("class/thermal/thermal_zone1"));
 bench_telemetry::Probe probe(fixture.root());
 auto value = probe.read();
 require(value.frequency_khz == -1, "missing frequency is -1, never zero");
 require(value.thermal_zones[1].zone == "thermal_zone1" && value.thermal_zones[1].type.empty() &&
         !value.thermal_zones[1].temperature_millic, "retain zone with missing type and temperature");
 for (const std::string invalid : {"", " \n", "bad\n", "42000oops\n", "42.5\n", "12 34\n",
                                   "999999999999999999999999999999999999999999999999\n"}) {
  fixture.write(frequency, invalid);
  fixture.write("class/thermal/thermal_zone0/temp", invalid);
  value = probe.read();
  require(value.frequency_khz == -1 && !value.thermal_zones[0].temperature_millic,
          "reject invalid or overflowing numeric data: " + invalid);
  require(value.thermal_zones[0].zone == "thermal_zone0" && value.thermal_zones[0].type == "soc",
          "invalid temperature retains metadata");
 }
 for (const std::string invalid : {"0\n", "-2000\n"}) {
  fixture.write(frequency, invalid);
  require(probe.read().frequency_khz == -1, "nonpositive CPU frequency is unavailable");
 }
 fixture.write("class/thermal/thermal_zone0/temp", "0\n");
 require(probe.read().thermal_zones[0].temperature_millic == 0, "zero Celsius is a valid temperature");
 fixture.write("class/thermal/thermal_zone0/temp", "-2000\n");
 require(probe.read().thermal_zones[0].temperature_millic == -2000, "negative Celsius is a valid temperature");
}

void test_disappearing_files_and_selected_cpu() {
 Fixture fixture;
 fixture.write("devices/system/cpu/cpu3/cpufreq/scaling_cur_freq", "800000\n");
 fixture.zone("thermal_zone0", "cpu\n", "42000\n");
 bench_telemetry::Probe probe(fixture.root(), 3);
 require(probe.read().frequency_khz == 800000, "respect the selected CPU");
 require(probe.read().thermal_zones[0].temperature_millic == 42000, "initial temperature exists");
 fs::remove(fixture.path("class/thermal/thermal_zone0/temp"));
 fs::remove(fixture.path("devices/system/cpu/cpu3/cpufreq/scaling_cur_freq"));
 const auto value = probe.read();
 require(value.frequency_khz == -1 && !value.thermal_zones[0].temperature_millic,
         "files removed between reads become unavailable");
 require(value.thermal_zones[0].zone == "thermal_zone0" && value.thermal_zones[0].type == "cpu",
         "temperature disappearance retains zone and cached type");
}

void test_temperature_boundaries() {
 Fixture fixture;
 fixture.zone("thermal_zone0", "cpu\n", "-1\n");
 bench_telemetry::Probe probe(fixture.root());
 require(probe.read().thermal_zones[0].temperature_millic == -1,
         "a valid -1 millidegree temperature is present");
 require(bench_telemetry::json(probe.read()).find("\"temperature_millic\":-1}") != std::string::npos,
         "a valid -1 millidegree temperature must remain numeric in JSON");
 fixture.write("class/thermal/thermal_zone0/temp", "-273150\n");
 require(probe.read().thermal_zones[0].temperature_millic == -273150,
         "absolute zero is a valid temperature boundary");
 fixture.write("class/thermal/thermal_zone0/temp", "-273151\n");
 require(!probe.read().thermal_zones[0].temperature_millic,
         "temperature below absolute zero has no value");
 require(bench_telemetry::json(probe.read()).find("\"temperature_millic\":null}") != std::string::npos,
         "temperature below absolute zero is unavailable");
}

void test_json_escaping_and_nulls() {
 bench_telemetry::Environment value{1600000, {{"thermal_zone0", "cpu", 42000}}};
 require(bench_telemetry::json(value) ==
         "{\"frequency_khz\":1600000,\"thermal_zones\":[{\"zone\":\"thermal_zone0\",\"type\":\"cpu\",\"temperature_millic\":42000}]}",
         "serialize complete readings with units in field names");
 value = {-1, {{"C:\\sys\\thermal_\"zone\"", std::string("a\b\f\n\r\t\0\x01", 8), std::nullopt}}};
 require(bench_telemetry::json(value) ==
         "{\"frequency_khz\":null,\"thermal_zones\":[{\"zone\":\"C:\\\\sys\\\\thermal_\\\"zone\\\"\",\"type\":\"a\\b\\f\\n\\r\\t\\u0000\\u0001\",\"temperature_millic\":null}]}",
         "escape paths, quotes, and all control characters; serialize unavailable values as null");
 require(bench_telemetry::json({-1, {}}) == "{\"frequency_khz\":null,\"thermal_zones\":[]}",
         "serialize unavailable telemetry as valid JSON");
 require(bench_telemetry::json({800000, {{"z", "t", -2000}}}).find("\"temperature_millic\":-2000") != std::string::npos,
         "serialize a valid negative temperature as a number");
}
} // namespace

int main() {
 try {
  test_valid_readings_and_sorted_discovery();
  test_missing_and_invalid_readings();
  test_disappearing_files_and_selected_cpu();
  test_temperature_boundaries();
  test_json_escaping_and_nulls();
  std::cout << "telemetry tests passed\n";
  return 0;
 } catch (const std::exception& error) {
  std::cerr << error.what() << '\n';
  return 1;
 }
}
