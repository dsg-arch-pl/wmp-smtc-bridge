#include "audio.h"

#include <unknwn.h>

#include <audiopolicy.h>
#include <mmdeviceapi.h>

#include <algorithm>

#include <winrt/base.h>

namespace wmpb {

AudioState GetAudioState(const std::vector<DWORD>& pids) {
    if (pids.empty()) return AudioState::Unknown;
    try {
        winrt::com_ptr<IMMDeviceEnumerator> enumerator;
        if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, IID_PPV_ARGS(enumerator.put()))))
            return AudioState::Unknown;
        winrt::com_ptr<IMMDeviceCollection> devices;
        if (FAILED(enumerator->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, devices.put()))) return AudioState::Unknown;
        UINT deviceCount = 0;
        devices->GetCount(&deviceCount);

        bool any = false, active = false;
        for (UINT i = 0; i < deviceCount; ++i) {  // every active output device: the player may use a non-default one
            winrt::com_ptr<IMMDevice> device;
            if (FAILED(devices->Item(i, device.put()))) continue;
            winrt::com_ptr<IAudioSessionManager2> manager;
            if (FAILED(device->Activate(__uuidof(IAudioSessionManager2), CLSCTX_ALL, nullptr, manager.put_void()))) continue;
            winrt::com_ptr<IAudioSessionEnumerator> sessions;
            if (FAILED(manager->GetSessionEnumerator(sessions.put()))) continue;
            int count = 0;
            sessions->GetCount(&count);
            for (int j = 0; j < count; ++j) {
                winrt::com_ptr<IAudioSessionControl> control;
                if (FAILED(sessions->GetSession(j, control.put()))) continue;
                auto control2 = control.try_as<IAudioSessionControl2>();
                DWORD pid = 0;
                if (!control2 || FAILED(control2->GetProcessId(&pid))) continue;
                if (std::find(pids.begin(), pids.end(), pid) == pids.end()) continue;
                any = true;
                AudioSessionState state = AudioSessionStateInactive;
                if (SUCCEEDED(control->GetState(&state)) && state == AudioSessionStateActive) active = true;
            }
        }
        return active ? AudioState::Playing : (any ? AudioState::Idle : AudioState::Unknown);
    } catch (...) {
        return AudioState::Unknown;
    }
}

}  // namespace wmpb
