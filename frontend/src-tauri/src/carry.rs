//! A download that changes connection when one is no good, and carries on where the last one got to.
//!
//! The updater plugin fetches an installer over one connection and waits for it, however slow. On 2026-12-29
//! about one in six to Cloudflare was fast; the others brought 104 MB at 50 KB/s, over half an hour of it.
//! Primnox Setup and the engine have the same rule for what they fetch (installer/src/fetch.rs,
//! backend/primnox2/models/hub.py): what is learned about one holds for all three.
//!
//! Nothing here says whether the file is the right one. `updater.rs` checks its signature.

use std::time::{Duration, Instant};

use futures_util::StreamExt;
use tauri::Url;
use tauri_plugin_updater::Error;

/// The tests have servers of their own and no time to lose. Built with PRIMNOX_REAL_WAITS set they wait as the
/// app does, for the one that asks the real servers (updater.rs, `the_published_update_comes_and_is_genuine`).
const HURRIED: bool = cfg!(test) && option_env!("PRIMNOX_REAL_WAITS").is_none();

const fn wait(real: u64, in_tests: u64) -> Duration {
    Duration::from_millis(if HURRIED { in_tests } else { real })
}

/// How long a place may bring nothing at all before the next is asked.
const SILENCE: Duration = wait(30_000, 2_000);

/// The same in the middle of a file: a laptop changes networks, or a router starts again.
const LOST: Duration = wait(90_000, 3_000);

/// How long one connection may take to be answered.
const ANSWER: Duration = wait(10_000, 300);

/// Fewer bytes a second than this is a crawl.
const CRAWL: f64 = if HURRIED { 1e5 } else { 1e6 };

/// How long a crawl, or silence, is watched before a new connection. Twice as long from the second on: a line
/// that is slow by itself isn't helped by one, and loses about a tenth to them.
const PATIENCE: Duration = wait(5_000, 200);

/// How often the speed is looked at while nothing comes.
const LOOK: Duration = wait(500, 40);

fn fault(why: impl ToString) -> Error {
    Error::Network(why.to_string())
}

/// `url`, from its byte `from` on when that isn't the first.
async fn get(url: &Url, from: usize) -> Result<reqwest::Response, Error> {
    // As the plugin does before its check for updates, and with the same one: `ring` is deprecated for lacking
    // post-quantum algorithms, and changes when the plugin does. Without it, building a client ends the app.
    if rustls::crypto::CryptoProvider::get_default().is_none() {
        #[allow(deprecated)]
        let _ = rustls::crypto::ring::default_provider().install_default();
    }
    // A client of its own each time: one that is kept would go back to the connection that crawls.
    let mut asked = reqwest::Client::builder()
        .user_agent("Primnox-Updater")
        .connect_timeout(SILENCE)
        .read_timeout(SILENCE)
        .build()
        .map_err(fault)?
        .get(url.clone())
        .header("Accept", "application/octet-stream");
    if from > 0 {
        asked = asked.header("Range", format!("bytes={from}-"));
    }
    let said = asked.send().await.map_err(fault)?;
    if !said.status().is_success() {
        return Err(fault(format!("{url} answered {}", said.status())));
    }
    Ok(said)
}

/// Where a 206 says its bytes start.
fn starts_at(said: &reqwest::Response) -> Option<usize> {
    let range = said.headers().get("Content-Range")?.to_str().ok()?;
    range
        .strip_prefix("bytes ")?
        .split('-')
        .next()?
        .parse()
        .ok()
}

struct Coming {
    came: Vec<u8>,
    whole: Option<u64>,
    /// Can this place carry on in the middle of a file? Taken to be so until it doesn't.
    resumes: bool,
    patience: Duration,
    /// When the last byte came, over whichever connection.
    heard: Instant,
}

impl Coming {
    /// One connection, from where the last one got to. True: the file is whole. False: this one is no good.
    async fn over_one(
        &mut self,
        url: &Url,
        tell: &mut impl FnMut(u64, Option<u64>),
    ) -> Result<bool, Error> {
        let said = match tokio::time::timeout(ANSWER, get(url, self.came.len())).await {
            Ok(said) => said?,
            Err(_) => return Ok(false),
        };
        if said.status().as_u16() == 206 {
            if starts_at(&said) != Some(self.came.len()) {
                return Err(fault("other bytes than were asked for"));
            }
        } else {
            if !self.came.is_empty() {
                // It sends everything again, so another connection would only lose what this one brings.
                self.resumes = false;
                self.came.clear();
            }
            self.whole = said.content_length();
        }
        let mut stream = said.bytes_stream();
        let (mut since, mut had, mut last) = (Instant::now(), self.came.len(), Instant::now());
        loop {
            match tokio::time::timeout(LOOK, stream.next()).await {
                Ok(None) if self.whole.is_some_and(|w| w != self.came.len() as u64) => {
                    return Err(fault("the download broke off"))
                }
                Ok(None) => return Ok(true),
                Ok(Some(Err(e))) => return Err(fault(e)),
                Ok(Some(Ok(bytes))) => {
                    self.came.extend_from_slice(&bytes);
                    last = Instant::now();
                    self.heard = last;
                    tell(self.came.len() as u64, self.whole);
                }
                Err(_) => {}
            }
            if !self.resumes {
                continue;
            }
            if last.elapsed() >= PATIENCE {
                return Ok(false);
            }
            let took = since.elapsed();
            if took < self.patience {
                continue;
            }
            let rate = (self.came.len() - had) as f64 / took.as_secs_f64();
            let left = self
                .whole
                .map(|w| w.saturating_sub(self.came.len() as u64) as f64);
            if rate >= CRAWL {
                self.patience = PATIENCE;
            } else if left.is_none_or(|l| l > rate * took.as_secs_f64()) {
                self.patience = PATIENCE * 2;
                return Ok(false);
            }
            (since, had) = (Instant::now(), self.came.len());
        }
    }
}

/// What `url` gives, whole. `tell` hears how many bytes are here, and of how many when that is known.
pub async fn download(
    url: &Url,
    tell: &mut impl FnMut(u64, Option<u64>),
) -> Result<Vec<u8>, Error> {
    let mut it = Coming {
        came: vec![],
        whole: None,
        resumes: true,
        patience: PATIENCE,
        heard: Instant::now(),
    };
    loop {
        let said = it.over_one(url, tell).await;
        let begun = !it.came.is_empty();
        let in_time = it.heard.elapsed() < if begun { LOST } else { SILENCE };
        match said {
            Ok(true) => return Ok(it.came),
            Ok(false) if in_time => {}
            Ok(false) => return Err(fault("nothing comes any more")),
            // Broken off in the middle. Nothing at all yet is a place that is down: the caller has another.
            Err(_) if begun && it.resumes && in_time => tokio::time::sleep(LOOK).await,
            Err(e) => return Err(e),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{BufRead, BufReader, Write};
    use std::sync::{Arc, Mutex};

    type Does = fn(&mut std::net::TcpStream, &[u8]) -> std::io::Result<()>;

    fn fast(to: &mut std::net::TcpStream, rest: &[u8]) -> std::io::Result<()> {
        to.write_all(rest)
    }

    fn crawls(to: &mut std::net::TcpStream, rest: &[u8]) -> std::io::Result<()> {
        rest.chunks(300).try_for_each(|some| {
            std::thread::sleep(Duration::from_millis(20));
            to.write_all(some)
        })
    }

    fn breaks_off(to: &mut std::net::TcpStream, rest: &[u8]) -> std::io::Result<()> {
        to.write_all(&rest[..rest.len().min(1000)])
    }

    fn goes_quiet(to: &mut std::net::TcpStream, rest: &[u8]) -> std::io::Result<()> {
        breaks_off(to, rest)?;
        std::thread::sleep(Duration::from_secs(20));
        Ok(())
    }

    fn brings_nothing(_: &mut std::net::TcpStream, _: &[u8]) -> std::io::Result<()> {
        Ok(())
    }

    /// Downloads `size` bytes from a server whose first connection does the first of `each`, and so on; the
    /// last one goes for all that follow. Did it come whole and right, and from which byte each was asked.
    fn over(size: usize, resumes: bool, each: &'static [Does]) -> (Result<(), String>, Vec<usize>) {
        let body: Arc<Vec<u8>> = Arc::new((0..size).map(|n| (n * 7 % 251) as u8).collect());
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let url: Url = format!("http://{}/setup.exe", listener.local_addr().unwrap())
            .parse()
            .unwrap();
        let asked = Arc::new(Mutex::new(vec![]));
        let (starts, whole) = (asked.clone(), body.clone());
        std::thread::spawn(move || {
            for stream in listener.incoming() {
                let mut stream = stream.unwrap();
                let from: usize = BufReader::new(stream.try_clone().unwrap())
                    .lines()
                    .map(|l| l.unwrap().to_lowercase())
                    .take_while(|l| !l.is_empty())
                    .find_map(|l| {
                        let range = l.strip_prefix("range: bytes=")?;
                        range.trim_matches('-').parse().ok()
                    })
                    .unwrap_or(0);
                let does = each[starts.lock().unwrap().len().min(each.len() - 1)];
                starts.lock().unwrap().push(from);
                let whole = whole.clone();
                std::thread::spawn(move || {
                    let (from, status) = if from > 0 && resumes {
                        let range = format!("bytes {from}-{}/{}", whole.len() - 1, whole.len());
                        (from, format!("206 Part\r\ncontent-range: {range}"))
                    } else {
                        (0, "200 OK".to_string())
                    };
                    let rest = &whole[from..];
                    let _ = write!(
                        stream,
                        "HTTP/1.1 {status}\r\ncontent-length: {}\r\nconnection: close\r\n\r\n",
                        rest.len()
                    );
                    let _ = does(&mut stream, rest);
                });
            }
        });
        let mut told = 0;
        let said = tauri::async_runtime::block_on(download(&url, &mut |came, total| {
            assert!(came <= size as u64 && total == Some(size as u64));
            told = came;
        }));
        let said = said.map_err(|e| e.to_string()).map(|bytes| {
            assert!(bytes == *body, "other bytes than were sent");
            assert_eq!(told, size as u64);
        });
        let asked = asked.lock().unwrap().clone();
        (said, asked)
    }

    #[test]
    fn a_crawling_connection_is_dropped_and_the_next_carries_on_from_there() {
        let (said, asked) = over(300_000, true, &[crawls, crawls, fast]);
        assert_eq!((said, asked.len()), (Ok(()), 3));
        assert!(
            asked[0] == 0 && 0 < asked[1] && asked[1] < asked[2],
            "{asked:?}"
        );
    }

    #[test]
    fn seven_crawling_connections_in_a_row_do_not_take_long() {
        let began = Instant::now();
        let each: &[Does] = &[crawls, crawls, crawls, crawls, crawls, crawls, crawls, fast];
        let (said, asked) = over(300_000, true, each);
        assert_eq!((said, asked.len()), (Ok(()), 8));
        assert!(began.elapsed() < Duration::from_secs(8));
    }

    #[test]
    fn one_that_breaks_off_or_goes_quiet_is_carried_on() {
        let (said, asked) = over(300_000, true, &[breaks_off, goes_quiet, fast]);
        assert_eq!((said, asked), (Ok(()), vec![0, 1000, 2000]));
    }

    #[test]
    fn a_place_that_can_only_start_over_is_left_to_finish() {
        // The second one crawls as well, and has to be put up with: a third would begin at nothing again.
        let (said, asked) = over(30_000, false, &[crawls, crawls]);
        assert_eq!((said, asked.len()), (Ok(()), 2));
    }

    #[test]
    fn a_slow_line_is_not_reconnected_all_the_time() {
        let (said, asked) = over(45_000, true, &[crawls]);
        assert_eq!(said, Ok(()));
        // Three seconds of it, with a new connection every 0.4 (10 seconds outside the tests).
        assert!((2..=9).contains(&asked.len()), "{asked:?}");
    }

    #[test]
    fn a_place_that_brings_nothing_more_is_given_up_on() {
        let began = Instant::now();
        assert!(over(300_000, true, &[breaks_off, brings_nothing])
            .0
            .is_err());
        assert!(began.elapsed() < Duration::from_secs(8));
        // Nothing at all: the next place is asked at once.
        assert_eq!(over(300_000, true, &[brings_nothing]).1, [0]);
    }
}
