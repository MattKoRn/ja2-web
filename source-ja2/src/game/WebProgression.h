#pragma once
// Browser-only persistent progression bridge. Desktop retains vanilla behavior.
#include "Soldier_Control.h"
#include "Overhead.h"
#include <algorithm>
#ifdef __EMSCRIPTEN__
#include <emscripten.h>
#endif

inline bool WebAutoPlay()
{
#ifdef __EMSCRIPTEN__
	return EM_ASM_INT({ return window.__ja2AutoPlay && window.__ja2AutoPlay() ? 1 : 0; }) != 0;
#else
	return false;
#endif
}
inline bool WebAutoCamera()
{
#ifdef __EMSCRIPTEN__
	return EM_ASM_INT({ return window.__ja2AutoCamera && window.__ja2AutoCamera() ? 1 : 0; }) != 0;
#else
	return false;
#endif
}
inline bool WebAutoCenter()
{
#ifdef __EMSCRIPTEN__
	return EM_ASM_INT({ return window.__ja2AutoCenter && window.__ja2AutoCenter() ? 1 : 0; }) != 0;
#else
	return false;
#endif
}
inline int WebAutoStopThreshold()
{
#ifdef __EMSCRIPTEN__
	return EM_ASM_INT({ return window.__ja2AutoStopThreshold ? window.__ja2AutoStopThreshold() : 0; });
#else
	return 0;
#endif
}
inline void WebAutoCombatWounded()
{
#ifdef __EMSCRIPTEN__
	EM_ASM({ if (window.__ja2AutoCombatWounded) window.__ja2AutoCombatWounded(); });
#endif
}
inline int WebUpgradeEffect(int group)
{
#ifdef __EMSCRIPTEN__
	return EM_ASM_INT({ return window.__ja2UpgradeEffect ? window.__ja2UpgradeEffect($0) : 0; }, group);
#else
	(void)group;
	return 0;
#endif
}
inline INT8 WebEffectiveStat(const SOLDIERTYPE* s, int group, int value)
{
	if (s->bTeam == OUR_TEAM)
	{
		const int bonus = WebUpgradeEffect(group);
		if (bonus > 0) value = std::min(100, value + bonus);
	}
	return static_cast<INT8>(value);
}
inline bool WebUpgradeKill()
{
#ifdef __EMSCRIPTEN__
	return EM_ASM_INT({ return window.__ja2UpgradeKill ? window.__ja2UpgradeKill() : 0; }) != 0;
#else
	return false;
#endif
}
// Runtime-only ownership: the original engine flags are serialized, but
// its AI queue is not. Never infer browser ownership from a saved flag.
#ifdef __EMSCRIPTEN__
extern SOLDIERTYPE* gWebAutoMerc;
#endif
inline bool WebPlayerControlledByAI(const SOLDIERTYPE* s)
{
#ifdef __EMSCRIPTEN__
	return s && s == gWebAutoMerc && s->bTeam == OUR_TEAM &&
		(gTacticalStatus.uiFlags & INCOMBAT) &&
		(s->uiStatusFlags & SOLDIER_UNDERAICONTROL) && gTacticalStatus.ubCurrentTeam == OUR_TEAM;
#else
	(void)s;
	return false;
#endif
}
inline bool WebFriendlyCameraActive()
{
	return (gTacticalStatus.uiFlags & INCOMBAT) && WebAutoCamera();
}
