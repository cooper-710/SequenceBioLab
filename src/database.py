# src/database.py
"""
Player Database - SQLite schema and operations
"""
import sqlite3
import json
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

class PlayerDB:
    """Database operations for player data"""
    
    def __init__(self, db_path: str = "build/database/players.db"):
        """
        Initialize database connection.
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row  # Enable dict-like row access
        self._init_schema()
    
    def _init_schema(self):
        """Initialize database schema"""
        cursor = self.conn.cursor()
        
        # Teams table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS teams (
                team_id TEXT PRIMARY KEY,
                abbreviation TEXT,
                name TEXT,
                city TEXT,
                league TEXT,
                division TEXT,
                updated_at REAL
            )
        """)
        
        # Players table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS players (
                sportradar_id TEXT PRIMARY KEY,
                mlbam_id TEXT,
                name TEXT NOT NULL,
                first_name TEXT,
                last_name TEXT,
                position TEXT,
                primary_position TEXT,
                team_id TEXT,
                team_abbr TEXT,
                jersey_number TEXT,
                handedness TEXT,
                height TEXT,
                weight INTEGER,
                birth_date TEXT,
                birth_place TEXT,
                debut_date TEXT,
                updated_at REAL,
                FOREIGN KEY (team_id) REFERENCES teams(team_id)
            )
        """)
        
        # Player stats (time-series)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS player_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sportradar_id TEXT NOT NULL,
                season TEXT,
                stat_type TEXT,
                category TEXT,
                value REAL,
                updated_at REAL,
                FOREIGN KEY (sportradar_id) REFERENCES players(sportradar_id),
                UNIQUE(sportradar_id, season, stat_type, category)
            )
        """)
        
        # Player seasons (season-level aggregated stats)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS player_seasons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sportradar_id TEXT NOT NULL,
                season TEXT NOT NULL,
                games INTEGER,
                at_bats INTEGER,
                hits INTEGER,
                doubles INTEGER,
                triples INTEGER,
                home_runs INTEGER,
                rbi INTEGER,
                runs INTEGER,
                stolen_bases INTEGER,
                walks INTEGER,
                strikeouts INTEGER,
                avg REAL,
                obp REAL,
                slg REAL,
                ops REAL,
                updated_at REAL,
                FOREIGN KEY (sportradar_id) REFERENCES players(sportradar_id),
                UNIQUE(sportradar_id, season)
            )
        """)
        
        # Player history (transactions, team changes)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS player_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sportradar_id TEXT NOT NULL,
                date TEXT NOT NULL,
                event_type TEXT,
                from_team TEXT,
                to_team TEXT,
                details TEXT,
                updated_at REAL,
                FOREIGN KEY (sportradar_id) REFERENCES players(sportradar_id)
            )
        """)
        
        # Create indexes for common queries
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_players_name ON players(name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_players_team ON players(team_abbr)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_players_position ON players(position)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_player_seasons_player_season ON player_seasons(sportradar_id, season)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_player_stats_player_season ON player_stats(sportradar_id, season)")
        
        # Users table for authentication
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                first_name TEXT NOT NULL,
                last_name TEXT NOT NULL,
                created_at REAL NOT NULL
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
        
        self.conn.commit()
    
    def upsert_team(self, team_data: Dict[str, Any]):
        """Insert or update team"""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO teams 
            (team_id, abbreviation, name, city, league, division, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            team_data.get('id') or team_data.get('team_id'),
            team_data.get('abbreviation') or team_data.get('abbr'),
            team_data.get('name') or team_data.get('team_name'),
            team_data.get('city'),
            team_data.get('league'),
            team_data.get('division'),
            datetime.now().timestamp()
        ))
        self.conn.commit()
    
    def upsert_player(self, player_data: Dict[str, Any]):
        """Insert or update player"""
        cursor = self.conn.cursor()
        
        # Extract player ID (try multiple possible fields)
        player_id = (player_data.get('id') or 
                    player_data.get('player_id') or 
                    player_data.get('sportradar_id'))
        
        if not player_id:
            raise ValueError("Player data missing ID")
        
        cursor.execute("""
            INSERT OR REPLACE INTO players 
            (sportradar_id, mlbam_id, name, first_name, last_name, position, 
             primary_position, team_id, team_abbr, jersey_number, handedness,
             height, weight, birth_date, birth_place, debut_date, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            player_id,
            player_data.get('mlbam_id') or player_data.get('mlb_id'),
            player_data.get('name') or player_data.get('full_name') or 
                f"{player_data.get('first_name', '')} {player_data.get('last_name', '')}".strip(),
            player_data.get('first_name'),
            player_data.get('last_name'),
            player_data.get('position') or player_data.get('primary_position'),
            player_data.get('primary_position') or player_data.get('position'),
            player_data.get('team_id') or player_data.get('team', {}).get('id'),
            player_data.get('team_abbr') or player_data.get('team', {}).get('abbreviation'),
            player_data.get('jersey_number') or player_data.get('jersey'),
            player_data.get('handedness') or player_data.get('bats'),
            player_data.get('height'),
            player_data.get('weight'),
            player_data.get('birth_date') or player_data.get('date_of_birth'),
            player_data.get('birth_place'),
            player_data.get('debut_date') or player_data.get('mlb_debut'),
            datetime.now().timestamp()
        ))
        self.conn.commit()
    
    def upsert_player_season(self, player_id: str, season: str, stats: Dict[str, Any]):
        """Insert or update player season stats"""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO player_seasons
            (sportradar_id, season, games, at_bats, hits, doubles, triples,
             home_runs, rbi, runs, stolen_bases, walks, strikeouts,
             avg, obp, slg, ops, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            player_id,
            season,
            stats.get('games') or stats.get('games_played'),
            stats.get('at_bats') or stats.get('ab'),
            stats.get('hits') or stats.get('h'),
            stats.get('doubles') or stats.get('2b') or stats.get('doubles'),
            stats.get('triples') or stats.get('3b') or stats.get('triples'),
            stats.get('home_runs') or stats.get('hr'),
            stats.get('rbi') or stats.get('runs_batted_in'),
            stats.get('runs') or stats.get('r'),
            stats.get('stolen_bases') or stats.get('sb'),
            stats.get('walks') or stats.get('bb'),
            stats.get('strikeouts') or stats.get('so') or stats.get('k'),
            stats.get('avg') or stats.get('batting_average'),
            stats.get('obp') or stats.get('on_base_percentage'),
            stats.get('slg') or stats.get('slugging_percentage'),
            stats.get('ops') or stats.get('on_base_plus_slugging'),
            datetime.now().timestamp()
        ))
        self.conn.commit()
    
    def search_players(self, search: Optional[str] = None, team: Optional[str] = None,
                      position: Optional[str] = None, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        """Search players with filters"""
        cursor = self.conn.cursor()
        
        query = "SELECT * FROM players WHERE 1=1"
        params = []
        
        if search:
            query += " AND (name LIKE ? OR first_name LIKE ? OR last_name LIKE ?)"
            search_term = f"%{search}%"
            params.extend([search_term, search_term, search_term])
        
        if team:
            query += " AND team_abbr = ?"
            params.append(team.upper())
        
        if position:
            query += " AND position LIKE ?"
            params.append(f"%{position}%")
        
        query += " ORDER BY name LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]
    
    def get_player(self, player_id: str) -> Optional[Dict[str, Any]]:
        """Get player by ID"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM players WHERE sportradar_id = ?", (player_id,))
        row = cursor.fetchone()
        return dict(row) if row else None
    
    def get_player_seasons(self, player_id: str) -> List[Dict[str, Any]]:
        """Get all season stats for a player"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM player_seasons 
            WHERE sportradar_id = ? 
            ORDER BY season DESC
        """, (player_id,))
        rows = cursor.fetchall()
        return [dict(row) for row in rows]
    
    def get_player_current_season(self, player_id: str, season: str = "2024") -> Optional[Dict[str, Any]]:
        """Get current season stats for a player"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM player_seasons 
            WHERE sportradar_id = ? AND season = ?
        """, (player_id, season))
        row = cursor.fetchone()
        return dict(row) if row else None
    
    def get_all_teams(self) -> List[Dict[str, Any]]:
        """Get all teams"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM teams ORDER BY abbreviation")
        rows = cursor.fetchall()
        return [dict(row) for row in rows]
    
    def count_players(self, search: Optional[str] = None, team: Optional[str] = None,
                     position: Optional[str] = None) -> int:
        """Count players matching filters"""
        cursor = self.conn.cursor()
        
        query = "SELECT COUNT(*) FROM players WHERE 1=1"
        params = []
        
        if search:
            query += " AND (name LIKE ? OR first_name LIKE ? OR last_name LIKE ?)"
            search_term = f"%{search}%"
            params.extend([search_term, search_term, search_term])
        
        if team:
            query += " AND team_abbr = ?"
            params.append(team.upper())
        
        if position:
            query += " AND position LIKE ?"
            params.append(f"%{position}%")
        
        cursor.execute(query, params)
        return cursor.fetchone()[0]
    
    def close(self):
        """Close database connection"""
        self.conn.close()

    # ---------------------------
    # Authentication helpers
    # ---------------------------

    def create_user(self, email: str, password_hash: str, first_name: str, last_name: str) -> int:
        """Insert a new user and return the user ID."""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO users (email, password_hash, first_name, last_name, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (
            (email or "").strip().lower(),
            password_hash,
            (first_name or "").strip(),
            (last_name or "").strip(),
            datetime.now().timestamp()
        ))
        self.conn.commit()
        return cursor.lastrowid

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Retrieve a user record by email."""
        if not email:
            return None
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM users WHERE email = ?", ((email or "").strip().lower(),))
        row = cursor.fetchone()
        return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Retrieve a user record by ID."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

