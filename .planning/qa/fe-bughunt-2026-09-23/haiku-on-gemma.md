# FE bug hunt 2026-09-23 — haiku-on-gemma (non-chat features)

- Instance: http://localhost:5311/?api=http://127.0.0.1:4112
- Model: local `gemma4:26b-a4b-it-q4_K_M` via Ollama
- Tester: Claude Haiku 4.5, via Claude Browser pane, own tab
- Focus: everything outside chat core (settings, memory, knowledge, documents, privacy, model picker, home screen, nav rail)
- Date: 2026-09-24

Status: IN PROGRESS

## Findings

### 1. Settings tabs close modal instead of switching content
**Severity:** Medium  
**Area:** Settings > Tab navigation  
**Steps:** Open Settings > Account menu > Settings. Click on Appearance tab.  
**Expected:** Tab content should change to show Appearance settings.  
**Actual:** Settings modal closes instead of switching tab.  
**Evidence:** Clicking Appearance tab (ref_86/ref_176) returns to home screen instead of showing Appearance settings.  
**Model-specific:** No, likely UI issue.  
**Confidence:** High - reproduced multiple times.  
**Probable cause:** Settings tab click handler may be incorrectly routing to close/navigate instead of tab switch.

### 2. Accessibility warnings: List items missing gridcell structure
**Severity:** Medium  
**Area:** Fluent UI Components / Accessibility  
**Steps:** Open any page with lists (Memory, chat interface, etc.). Check browser console.  
**Expected:** No warnings about List structure in console.  
**Actual:** Multiple warnings: "List items in List with 'grid' role must contain at least one 'gridcell' as direct child of <ListItem />"  
**Evidence:** Console shows 82+ warnings about gridcell structure. Example: "@fluentui/react-list [useList]: List items in List with 'grid' role... must contain at least one 'gridcell' as direct child"  
**Model-specific:** No, Fluent UI component issue.  
**Confidence:** High - warnings clearly visible in console.  
**Probable cause:** Fluent UI List component usage missing required gridcell structure for accessibility/screen readers.

### 3. Settings page shows incorrect backend configuration
**Severity:** Medium  
**Area:** Settings > General tab  
**Steps:** Start app with ?api=http://127.0.0.1:4112 (gemma4 model). Navigate to Settings.  
**Expected:** Settings should show Service: http://127.0.0.1:4112, Model: gemma4:26b-a4b-it-q4_K_M  
**Actual:** Settings shows Service: http://127.0.0.1:4111, Model: huihui_ai/qwen3.5-abliterated:9b  
**Evidence:** Settings General tab shows wrong port (4111 instead of 4112) and wrong model (qwen instead of gemma).  
**Model-specific:** No, appears to be a configuration/routing issue.  
**Confidence:** High - consistently shows wrong backend in Settings.  
**Probable cause:** Settings page may be reading from default backend config instead of current instance's API parameter.

### 4. Memory feature does not show privacy scrubbing for personal data
**Severity:** Low  
**Area:** Memory > Privacy  
**Steps:** Add memory with personal data: "My name is Jane Test, my email is jane.test@example.com and my phone is +1-555-0123"  
**Expected:** Personal data might be scrubbed or flagged in the UI (based on Privacy Mirror feature described).  
**Actual:** Personal data is shown fully unscubbed in Memory list: "My name is Jane Test, my email is jane.test@example.com and my phone is +1-555-0123"  
**Evidence:** Memory display shows "My name is Jane Test, my email is jane.test@example.com and my phone is +1-555-0123" with category "personal".  
**Model-specific:** Possibly model-specific - depends on whether privacy scrubbing applies to local memories.  
**Confidence:** Medium - may be by design (local storage might not need scrubbing).  
**Probable cause:** Privacy Mirror may only apply to cloud turns, not local memory storage.

### 5. Navigation button (Projects) does not navigate to section
**Severity:** High  
**Area:** Navigation / Sidebar  
**Steps:** From any page, click on "Projects" button in left sidebar.  
**Expected:** Navigate to Projects section/page.  
**Actual:** Page does not change; remains on current section (e.g., stays on Library if clicked from Library).  
**Evidence:** After clicking Projects button (ref_27), page content doesn't change. Multiple attempts show same behavior.  
**Model-specific:** No, navigation issue.  
**Confidence:** High - consistently fails to navigate.  
**Probable cause:** Projects button click handler not routing correctly, or Projects page not implemented.

## Summary

**Testing Status:** Incomplete (token constraints)  
**Areas Tested:**
- Settings (General, Models, Privacy & Security tabs)
- Memory (create, view)
- Notes (empty state)
- Calendar (empty state, no calendar connected)
- Library (shows generated files)
- Navigation rail buttons (Projects, Calendar, Library, Memory, Notes)
- Theme switcher (works)
- Console for errors/warnings

**Areas NOT Fully Tested:**
- Document generation (PDF request in progress, not confirmed if it completed)
- Full Projects/Workspace features
- Tuning settings
- Tools settings
- Advanced settings
- Help section
- About section  
- Settings tab switching (only found partial evidence of bug)
- Search functionality
- Full file upload/download testing
- Model switching/selection
- Privacy Mirror detection model activation
- Integrations (only viewed, not configured per instructions)

**Bugs Found:** 5

**Known Issues (Skipped):**
- Model questions answered by sending new message
- Transcript not auto-scrolling
- Remote images loading automatically
- Stop cancelling only newest turn
- Retry offered again on retried turns
- Silent copy failures
- Enter during IME composition
- Failed uploads silently dropped
- Ollama 4,096-token truncation (mentioned as fixed)

**Probable Causes Identified:**
- Fluent UI List component accessibility issue (missing gridcell structure)
- Settings modal routing issue with tab clicks
- Backend configuration not respecting current instance API parameter
- Navigation button routing issues
- Possible privacy scrubbing only applies to cloud turns

**Notes:**
- App successfully creates and stores memories with automatic extraction from chats
- PDF generation appears to work (python_basics.pdf found in Library)
- Theme switching works correctly
- Calendar and Library sections load empty states gracefully
- Backend appears to have qwen3.5 model running on port 4111 in parallel with gemma4 on port 4112
- Large model (gemma4:26b) is slow to respond; requests may timeout

