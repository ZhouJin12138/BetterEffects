//! Scripts other programs give BAE on a Mac, as they do After Effects: from `osascript`,
//! `tell application "BAE" to DoScriptFile "/path/x.jsx"` and `DoScript "…"` answer with what
//! the script comes to. `assets/macos/bae.sdef` in the package names the two; AppleScript sends
//! them as the Apple events After Effects takes.
//!
//! The event waits (`suspendCurrentAppleEvent`) until the window has run the script.

use std::sync::Mutex;

use bae_platform::cli::Script;
use objc2::rc::Retained;
use objc2::runtime::{AnyClass, AnyObject, ClassBuilder, NSObject, Sel};
use objc2::{ClassType as _, class, msg_send, sel};
use objc2_foundation::{NSString, NSURL};

const fn code(four: &[u8; 4]) -> u32 {
    u32::from_be_bytes(*four)
}
const SUITE: u32 = code(b"misc");
const DO_SCRIPT: u32 = code(b"dosc");
const DO_SCRIPT_FILE: u32 = code(b"file");
const DIRECT: u32 = code(b"----");
const ERROR_NUMBER: u32 = code(b"errn");
const ERROR_TEXT: u32 = code(b"errs");
/// Attributes of an event: the user of the program that sent it, and where that program is.
const SENDER_USER: u32 = code(b"seid");
const SOURCE: u32 = code(b"esrc");
/// `kAERemoteProcess`
const REMOTE: i32 = 4;
/// `errOSAScriptError`: the script said what is wrong.
const SCRIPT_ERROR: i32 = -2700;

type Run = Box<dyn Fn(Asked) + Send>;

/// Who runs them. Set once by [`install`]; a `Mutex` so a test can swap it.
static RUN: Mutex<Option<Run>> = Mutex::new(None);

/// A script that another program waits for.
#[derive(Debug)]
pub struct Asked {
    pub script: Script,
    /// The suspended event (`NSAppleEventManagerSuspensionID`).
    event: usize,
}

impl Asked {
    /// Gives the other program what the script came to. On the main thread.
    pub fn answer(self, came_to: Result<String, String>) {
        // SAFETY: the shared manager on the main thread; `event` is suspended and is
        // resumed once, here.
        unsafe {
            let manager = manager();
            let event = self.event as *const std::ffi::c_void;
            let reply: *mut AnyObject = msg_send![manager, replyAppleEventForSuspensionID: event];
            fill(reply, came_to);
            let (): () = msg_send![manager, resumeWithSuspensionID: event];
        }
    }
}

unsafe fn manager() -> *mut AnyObject {
    // SAFETY: a class of Foundation and its shared instance.
    unsafe { msg_send![class!(NSAppleEventManager), sharedAppleEventManager] }
}

/// # Safety
/// `reply` is an `NSAppleEventDescriptor` of a reply, or null.
unsafe fn fill(reply: *mut AnyObject, came_to: Result<String, String>) {
    if reply.is_null() {
        return;
    }
    let set = |text: &str, key: u32| {
        let text = NSString::from_str(text);
        // SAFETY: as the caller says; the descriptor is made here.
        unsafe {
            let d = class!(NSAppleEventDescriptor);
            let text: *mut AnyObject = msg_send![d, descriptorWithString: &*text];
            let (): () = msg_send![reply, setParamDescriptor: text, forKeyword: key];
        }
    };
    match came_to {
        Ok(text) => set(&text, DIRECT),
        Err(error) => {
            set(&error, ERROR_TEXT);
            // SAFETY: as above.
            unsafe {
                let d = class!(NSAppleEventDescriptor);
                let number: *mut AnyObject = msg_send![d, descriptorWithInt32: SCRIPT_ERROR];
                let (): () = msg_send![reply, setParamDescriptor: number, forKeyword: ERROR_NUMBER];
            }
        }
    }
}

/// The script in `event`: text, or the file it names (as a file, or its path as text).
///
/// # Safety
/// `event` is an `NSAppleEventDescriptor` of one of the two events.
unsafe fn script_in(event: *mut AnyObject) -> Option<Script> {
    // SAFETY: as the caller says; what is asked for may be null.
    unsafe {
        let id: u32 = msg_send![event, eventID];
        let direct: *mut AnyObject = msg_send![event, paramDescriptorForKeyword: DIRECT];
        if direct.is_null() {
            return None;
        }
        let text: Option<Retained<NSString>> = msg_send![direct, stringValue];
        if id == DO_SCRIPT {
            return Some(Script::Source(text?.to_string()));
        }
        // (A path as text is no file to the descriptor.)
        let path = text.map(|t| t.to_string()).filter(|t| t.starts_with('/'));
        let path = path.or_else(|| {
            let url: Option<Retained<NSURL>> = msg_send![direct, fileURLValue];
            url?.path().map(|p| p.to_string())
        });
        Some(Script::File(path?.into()))
    }
}

/// Whether a program of this user, on this computer, sent `event`.
///
/// # Safety
/// `event` is an `NSAppleEventDescriptor` of an event.
unsafe fn is_ours(event: *mut AnyObject) -> bool {
    // SAFETY: as the caller says; an attribute may be missing.
    let number = |attribute: u32| unsafe {
        let value: *mut AnyObject = msg_send![event, attributeDescriptorForKeyword: attribute];
        (!value.is_null()).then(|| -> i32 { msg_send![value, int32Value] })
    };
    // SAFETY: a plain question.
    let user = unsafe { libc::geteuid() };
    number(SOURCE) != Some(REMOTE) && number(SENDER_USER).is_none_or(|of| of as u32 == user)
}

/// `-(void)takeScript:(NSAppleEventDescriptor *)event reply:(NSAppleEventDescriptor *)reply`.
unsafe extern "C-unwind" fn take(
    _this: *mut AnyObject,
    _cmd: Sel,
    event: *mut AnyObject,
    reply: *mut AnyObject,
) {
    // SAFETY: AppKit calls it with the event and its reply on the main thread.
    unsafe {
        if !is_ours(event) {
            return fill(reply, Err("only programs of the same user".into()));
        }
        let run = RUN.lock().unwrap();
        match (script_in(event), run.as_ref()) {
            (Some(script), Some(run)) => {
                let event: *const std::ffi::c_void = msg_send![manager(), suspendCurrentAppleEvent];
                run(Asked {
                    script,
                    event: event as usize,
                });
            }
            _ => fill(reply, Err("expected a script".into())),
        }
    }
}

fn handler_class() -> &'static AnyClass {
    const NAME: &std::ffi::CStr = c"BaeHandedScripts";
    AnyClass::get(NAME).unwrap_or_else(|| {
        let mut class = ClassBuilder::new(NAME, NSObject::class()).expect("the name is ours");
        // SAFETY: a method of two objects and no result.
        unsafe {
            class.add_method(
                sel!(takeScript:reply:),
                take as unsafe extern "C-unwind" fn(_, _, _, _),
            );
        }
        class.register()
    })
}

/// Takes the two events from now on. `run` runs a script and answers ([`Asked::answer`]). Call
/// it on the main thread.
pub fn install(run: impl Fn(Asked) + Send + 'static) {
    *RUN.lock().unwrap() = Some(Box::new(run));
    // SAFETY: a class of ours; the manager does not hold its handler, which stays for good.
    unsafe {
        let handler: Retained<NSObject> = msg_send![handler_class(), new];
        let handler = Retained::into_raw(handler);
        for event in [DO_SCRIPT, DO_SCRIPT_FILE] {
            let (): () = msg_send![
                manager(),
                setEventHandler: handler,
                andSelector: sel!(takeScript:reply:),
                forEventClass: SUITE,
                andEventID: event
            ];
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The event as AppleScript sends it.
    fn event(id: u32, direct: *mut AnyObject) -> *mut AnyObject {
        // SAFETY: descriptors of Foundation, alive in the test's pool.
        unsafe {
            let d = class!(NSAppleEventDescriptor);
            let target: *mut AnyObject = msg_send![d, currentProcessDescriptor];
            let event: *mut AnyObject = msg_send![
                d,
                appleEventWithEventClass: SUITE,
                eventID: id,
                targetDescriptor: target,
                returnID: -1_i16,
                transactionID: 0_i32
            ];
            let (): () = msg_send![event, setParamDescriptor: direct, forKeyword: DIRECT];
            event
        }
    }

    #[test]
    fn scripts_in_apple_events() {
        objc2::rc::autoreleasepool(|_| {
            let d = class!(NSAppleEventDescriptor);
            // SAFETY: descriptors of Foundation in this pool.
            let text = |s: &str| -> *mut AnyObject {
                unsafe { msg_send![d, descriptorWithString: &*NSString::from_str(s)] }
            };
            let script = |id, direct| unsafe { script_in(event(id, direct)) };
            assert_eq!(
                script(DO_SCRIPT, text("1 + 1")),
                Some(Script::Source("1 + 1".into()))
            );
            let file = Some(Script::File("/tmp/a b.jsx".into()));
            assert_eq!(script(DO_SCRIPT_FILE, text("/tmp/a b.jsx")), file);
            let url = NSURL::fileURLWithPath(&NSString::from_str("/tmp/a b.jsx"));
            // SAFETY: as above.
            let url: *mut AnyObject = unsafe { msg_send![d, descriptorWithFileURL: &*url] };
            assert_eq!(script(DO_SCRIPT_FILE, url), file);

            // Who sent it.
            // SAFETY: as above.
            unsafe {
                let user = libc::geteuid() as i32;
                for (attribute, value, ours) in [
                    (SENDER_USER, user, true),
                    (SENDER_USER, user + 1, false),
                    (SOURCE, REMOTE, false),
                    (SOURCE, 1, true),
                ] {
                    let event = event(DO_SCRIPT, text("1"));
                    let value: *mut AnyObject = msg_send![d, descriptorWithInt32: value];
                    let (): () =
                        msg_send![event, setAttributeDescriptor: value, forKeyword: attribute];
                    assert_eq!(is_ours(event), ours, "{attribute:x}");
                }
            }

            // What the other program is told.
            let reply = event(DO_SCRIPT, text(""));
            // SAFETY: a descriptor of an event takes parameters as one of a reply.
            unsafe {
                fill(reply, Ok("2".into()));
                let direct: *mut AnyObject = msg_send![reply, paramDescriptorForKeyword: DIRECT];
                let said: Retained<NSString> = msg_send![direct, stringValue];
                assert_eq!(said.to_string(), "2");
                fill(reply, Err("line 1: x".into()));
                let error: *mut AnyObject = msg_send![reply, paramDescriptorForKeyword: ERROR_TEXT];
                let said: Retained<NSString> = msg_send![error, stringValue];
                assert_eq!(said.to_string(), "line 1: x");
            }
        });
    }
}
