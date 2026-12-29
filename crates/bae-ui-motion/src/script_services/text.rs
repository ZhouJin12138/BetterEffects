//! The bytes of the text files scripts read and write (`File.encoding`).

use serde_json::{Value, json};

use super::Result;

/// `File.encoding`.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Encoding {
    /// A character is one byte (0–255), as AE reads and writes such files.
    Binary,
    Utf8,
    /// Two bytes for each unit; the high one first?
    Utf16 {
        high_first: bool,
    },
    /// One of the system's ([`bae_platform::code_page`]).
    #[cfg(any(windows, target_os = "macos"))]
    Page(u32),
}

impl Encoding {
    fn named(name: &str) -> Option<Self> {
        let upper = name.to_ascii_uppercase();
        Some(match upper.as_str() {
            "BINARY" => Self::Binary,
            "UTF-8" | "UTF8" => Self::Utf8,
            #[cfg(windows)]
            "CP65001" => Self::Utf8,
            "UTF-16" | "UTF16" | "UTF-16LE" | "UCS-2" | "UCS-2LE" | "UCS2" => {
                Self::Utf16 { high_first: false }
            }
            "UTF-16BE" | "UCS-2BE" => Self::Utf16 { high_first: true },
            #[cfg(any(windows, target_os = "macos"))]
            _ => Self::Page(bae_platform::code_page::named(name)?),
            // (A byte is a character of these, too.)
            #[cfg(not(any(windows, target_os = "macos")))]
            "ASCII" | "ISO-8859-1" | "LATIN1" => Self::Binary,
            #[cfg(not(any(windows, target_os = "macos")))]
            _ => return None,
        })
    }

    /// The one `args` name; without one, or with one nobody knows, the system's.
    fn of(args: &Value) -> Self {
        let name = args["encoding"].as_str().unwrap_or_default();
        Self::named(name).unwrap_or(Self::SYSTEMS)
    }

    #[cfg(not(windows))]
    const SYSTEMS: Self = Self::Utf8;
    #[cfg(windows)]
    const SYSTEMS: Self = Self::Page(0);
}

/// Whether text is written in an encoding of that name.
pub(super) fn has(name: &str) -> bool {
    Encoding::named(name).is_some()
}

/// Which encoding a file says it has, or looks like, and the bytes that say so.
fn marked(bytes: &[u8]) -> Option<(&'static str, usize)> {
    match bytes {
        [0xEF, 0xBB, 0xBF, ..] => Some(("UTF-8", 3)),
        [0xFF, 0xFE, ..] => Some(("UCS-2LE", 2)),
        [0xFE, 0xFF, ..] => Some(("UCS-2BE", 2)),
        // Text without a mark: every other byte of its letters is 0.
        _ => {
            let sample = &bytes[..bytes.len().min(256) & !1];
            let zeros = |at: usize| sample.iter().skip(at).step_by(2).filter(|b| **b == 0);
            let most = sample.len() / 4;
            match (zeros(0).count(), zeros(1).count()) {
                (0, n) if n > most => Some(("UCS-2LE", 0)),
                (n, 0) if n > most => Some(("UCS-2BE", 0)),
                _ => None,
            }
        }
    }
}

/// `{text, encoding, bom}`: the text as it is, line ends included, the
/// encoding it is read in and the bytes at its start that are not text.
pub(super) fn read(bytes: &[u8], args: &Value) -> Value {
    let name = args["encoding"].as_str().unwrap_or_default();
    let mark = marked(bytes);
    let mut encoding = Encoding::of(args);
    let (mut said, mut bom) = (if name.is_empty() { "UTF-8" } else { name }, 0);
    // What a file says of itself goes before the system's encoding, and gives
    // the order of the two bytes.
    let systems = name.is_empty() || cfg!(windows) && encoding == ansi();
    if let Some((found, n)) = mark
        && let Some(is) = Encoding::named(found)
    {
        let wide = |one| matches!(one, Encoding::Utf16 { .. });
        if systems || is == encoding || n > 0 && wide(is) && wide(encoding) {
            (encoding, bom) = (is, n);
            if systems {
                said = found;
            }
        }
    }
    // Windows: ExtendScript looks at the first 2 KiB. A character of several
    // bytes can straddle the end of that.
    if systems && mark.is_none() && cfg!(windows) {
        let sample = &bytes[..bytes.len().min(2048)];
        let no = |e: std::str::Utf8Error| e.error_len().is_some() || bytes.len() == sample.len();
        if !sample.is_ascii() && !std::str::from_utf8(sample).is_err_and(no) {
            (encoding, said) = (Encoding::Utf8, "UTF-8");
        }
    }
    let rest = &bytes[bom..];
    let lossy = || String::from_utf8_lossy(rest).into_owned();
    let text = match encoding {
        Encoding::Binary => rest.iter().map(|b| char::from(*b)).collect(),
        Encoding::Utf8 => lossy(),
        Encoding::Utf16 { high_first } => {
            let unit = |b: &[u8]| {
                let b = [b[0], b[1]];
                if high_first {
                    u16::from_be_bytes(b)
                } else {
                    u16::from_le_bytes(b)
                }
            };
            String::from_utf16_lossy(&rest.chunks_exact(2).map(unit).collect::<Vec<_>>())
        }
        #[cfg(any(windows, target_os = "macos"))]
        Encoding::Page(page) => {
            bae_platform::code_page::decode(page, rest).unwrap_or_else(|_| lossy())
        }
    };
    json!({"text": text, "encoding": said, "bom": bom})
}

#[cfg(windows)]
fn ansi() -> Encoding {
    match bae_platform::code_page::ansi() {
        65001 => Encoding::Utf8,
        page => Encoding::Page(page),
    }
}
#[cfg(not(windows))]
fn ansi() -> Encoding {
    Encoding::SYSTEMS
}

pub(super) fn bytes(text: &str, args: &Value) -> Result<Vec<u8>> {
    let units = || text.encode_utf16();
    Ok(match Encoding::of(args) {
        Encoding::Binary => units().map(|c| c as u8).collect(),
        Encoding::Utf8 => text.as_bytes().to_vec(),
        Encoding::Utf16 { high_first: true } => units().flat_map(u16::to_be_bytes).collect(),
        Encoding::Utf16 { high_first: false } => units().flat_map(u16::to_le_bytes).collect(),
        #[cfg(any(windows, target_os = "macos"))]
        Encoding::Page(page) => {
            bae_platform::code_page::encode(page, text).map_err(|e| e.to_string())?
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_files_text_says_what_it_is() {
        let read = |bytes: &[u8], encoding: &str| {
            let v = read(bytes, &json!({"encoding": encoding}));
            let part = |key: &str| v[key].as_str().unwrap().to_owned();
            (part("text"), part("encoding"), v["bom"].as_u64().unwrap())
        };
        let is = |text: &str, encoding: &str, bom: u64| (text.to_owned(), encoding.to_owned(), bom);
        assert_eq!(read(b"g\xc3\xbc\r\n", "UTF-8"), is("gü\r\n", "UTF-8", 0));
        assert_eq!(read(b"\xef\xbb\xbfg", "UTF-8"), is("g", "UTF-8", 3));
        assert_eq!(read(b"g\xc3\xbc\r", "BINARY"), is("gÃ¼\r", "BINARY", 0));
        assert_eq!(read(b"\xff\xfea\0", "UTF-16"), is("a", "UTF-16", 2));
        assert_eq!(read(b"\xfe\xff\0a", "UTF-16"), is("a", "UTF-16", 2));
        // Without a name the file's own mark, or what it looks like.
        assert_eq!(read(b"\xff\xfea\0\xfc\0", ""), is("aü", "UCS-2LE", 2));
        assert_eq!(read(b"a\0\xfc\0\x0d\0", ""), is("aü\r", "UCS-2LE", 0));
        assert_eq!(read(b"\xef\xbb\xbfg", ""), is("g", "UTF-8", 3));
        assert_eq!(read(b"", ""), is("", "UTF-8", 0));
        if cfg!(any(windows, target_os = "macos")) {
            assert_eq!(read(b"\xd6\xd0a", "GBK"), is("中a", "GBK", 0));
            assert_eq!(read(b"\xfc", "windows-1252"), is("ü", "windows-1252", 0));
            assert_eq!(
                bytes("中a", &json!({"encoding": "GBK"})).unwrap(),
                b"\xd6\xd0a"
            );
        }
        let wide = json!({"encoding": "UTF-16"});
        assert_eq!(bytes("\u{feff}a", &wide).unwrap(), b"\xff\xfea\0");
        assert!(has("utf-8") && has("UTF-16") && has("LATIN1") && !has("nonsense"));
    }
}
