#pragma once
#include <linux/perf_event.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <array>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>

// Scoped per-thread hardware group. Includes user and kernel, excludes HV.
// Raw counts are never silently scaled; enabled/running time is reported.
struct PmuValues { std::uint64_t enabled=0,running=0,cycles=0,instructions=0,branches=0,branch_misses=0; };
class PmuGroup {
 std::array<int,4> fd_{{-1,-1,-1,-1}};
 std::uint64_t start_enabled_=0,start_running_=0;
 void close_all(){for(auto&fd:fd_)if(fd>=0){close(fd);fd=-1;}}
 std::array<std::uint64_t,7> read_group(){
  std::array<std::uint64_t,7> values{};ssize_t bytes;
  do{bytes=read(fd_[0],values.data(),sizeof(values));}while(bytes<0 && errno==EINTR);
  if(bytes!=static_cast<ssize_t>(sizeof(values)) || values[0]!=4)throw std::runtime_error("PMU group read incomplete");
  return values;
 }
public:
 PmuGroup(){
  const std::array<std::uint64_t,4> events{PERF_COUNT_HW_CPU_CYCLES,PERF_COUNT_HW_INSTRUCTIONS,PERF_COUNT_HW_BRANCH_INSTRUCTIONS,PERF_COUNT_HW_BRANCH_MISSES};
  for(std::size_t i=0;i<events.size();++i){
   perf_event_attr attr{};attr.type=PERF_TYPE_HARDWARE;attr.size=sizeof(attr);attr.config=events[i];
   attr.disabled=i==0;attr.exclude_hv=1;attr.read_format=PERF_FORMAT_GROUP|PERF_FORMAT_TOTAL_TIME_ENABLED|PERF_FORMAT_TOTAL_TIME_RUNNING;
   fd_[i]=static_cast<int>(syscall(SYS_perf_event_open,&attr,0,-1,i==0?-1:fd_[0],PERF_FLAG_FD_CLOEXEC));
   if(fd_[i]<0){const std::string error=std::strerror(errno);close_all();throw std::runtime_error("PMU group open: "+error);}
  }
 }
 PmuGroup(const PmuGroup&)=delete;PmuGroup&operator=(const PmuGroup&)=delete;
 ~PmuGroup(){close_all();}
 void start(){
  // RESET clears event counts, not cumulative enabled/running time.
  const auto before=read_group();start_enabled_=before[1];start_running_=before[2];
  if(ioctl(fd_[0],PERF_EVENT_IOC_RESET,PERF_IOC_FLAG_GROUP)<0 || ioctl(fd_[0],PERF_EVENT_IOC_ENABLE,PERF_IOC_FLAG_GROUP)<0)
   throw std::runtime_error("PMU enable failed");
 }
 PmuValues stop(){
  if(ioctl(fd_[0],PERF_EVENT_IOC_DISABLE,PERF_IOC_FLAG_GROUP)<0)throw std::runtime_error("PMU disable failed");
  const auto values=read_group();
  if(values[1]<start_enabled_ || values[2]<start_running_)throw std::runtime_error("PMU time reversed");
  return {values[1]-start_enabled_,values[2]-start_running_,values[3],values[4],values[5],values[6]};
 }
};
