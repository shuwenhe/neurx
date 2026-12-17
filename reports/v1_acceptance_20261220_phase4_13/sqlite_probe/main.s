package main
extern "sqlite3:sqlite3_libversion_number" func sqlite_version() int
func main() int {
    if sqlite_version() <= 0 { return 1 }
    return 0
}
