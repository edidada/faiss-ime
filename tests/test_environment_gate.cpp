#include "environment_gate.h"
#include <iostream>
#include <stdexcept>
#include <string>

int main() {
    try {
        bench_telemetry::Environment normal{1800000,{{"thermal_zone0","top",65000}}};
        check_environment(normal);
        for(const auto& env : {bench_telemetry::Environment{1600000,normal.thermal_zones},
                                bench_telemetry::Environment{1800000,{{"thermal_zone3","cluster0",85000}}}}) {
            bool stopped=false;
            try {check_environment(env);}
            catch(const std::runtime_error& error) {
                stopped=true;
                if(std::string(error.what()).find(bench_telemetry::json(env))==std::string::npos)
                    throw std::runtime_error("gate diagnostic lost triggering environment");
            }
            if(!stopped)throw std::runtime_error("gate did not stop");
        }
        std::cout<<"environment gate diagnostics passed\n";
        return 0;
    }catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 1;}
}
