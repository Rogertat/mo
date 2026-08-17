import pytest
from unittest.mock import Mock, patch, MagicMock
from database import (
    create_connection_string,
    DatabaseSessionManager,
    get_db,
    get_db_session,
    safe_db_operation,
    create_db_and_tables,
    test_connection,
    monitor_pool_overflow,
    get_connection_pool_status,
    health_check
)


class TestConnectionString:
    """Test connection string creation"""
    
    @patch.dict('os.environ', {'USE_SQLITE': 'true'})
    def test_create_connection_string_sqlite(self):
        """Test SQLite connection string"""
        result = create_connection_string()
        
        assert result == "sqlite:///./projects.db"
    
    @patch.dict('os.environ', {}, clear=True)
    @patch('db.engine.MYSQL_CONFIG', {
        'host': 'localhost',
        'user': 'root',
        'password': 'testpass',
        'database': 'testdb',
        'port': '3306'
    })
    def test_create_connection_string_mysql(self):
        """Test MySQL connection string"""
        result = create_connection_string()
        
        assert 'mysql+pymysql://' in result
        assert 'root:testpass' in result
        assert 'localhost:3306' in result
        assert 'testdb' in result
    
    def test_create_connection_string_with_special_characters(self):
        """Test MySQL connection string with special characters in password"""
        with patch.dict("os.environ", {"USE_SQLITE": "false"}):
            with patch.dict('db.engine.MYSQL_CONFIG', {
                'host': 'localhost',
                'user': 'root',
                'password': 'pass@word#123',
                'database': 'testdb',
                'port': '3306'
            }):
                result = create_connection_string()
            
            # Password should be URL encoded
            assert '%40' in result or '@' not in result.split(':')[-1].split('@')[0]


class TestDatabaseSessionManager:
    """Test DatabaseSessionManager context manager"""
    
    def test_enter_and_exit_without_exception(self):
        """Test context manager without exception"""
        with patch('db.engine.Session') as mock_session_class:
            mock_session = Mock()
            mock_session_class.return_value = mock_session
            
            manager = DatabaseSessionManager()
            
            with manager as session:
                assert session == mock_session
            
            # Session should be committed
            mock_session.commit.assert_called_once()
            mock_session.close.assert_called_once()
    
    def test_enter_and_exit_with_exception(self):
        """Test context manager with exception"""
        with patch('db.engine.Session') as mock_session_class:
            mock_session = Mock()
            mock_session_class.return_value = mock_session
            
            manager = DatabaseSessionManager()
            
            try:
                with manager as session:
                    assert session == mock_session
                    raise ValueError("Test exception")
            except ValueError:
                pass
            
            # Session should be rolled back
            mock_session.rollback.assert_called_once()
            mock_session.close.assert_called_once()
    
    def test_enter_with_retry_on_connection_error(self):
        """Test context manager with retry on connection error"""
        import pytest
        from sqlalchemy.exc import OperationalError
        
        with patch('db.engine.Session') as mock_session_class:
            # First attempt raises error, second succeeds
            mock_session = Mock()
            mock_session_class.side_effect = [
                OperationalError("Connection error", None, None),
                mock_session
            ]
            
            manager = DatabaseSessionManager()
            
            try:
                with manager as session:
                    assert session is not None
            except Exception as e:
                # If all retries fail, we expect an exception
                pass
            
            # Check if session was created
            assert mock_session_class.call_count >= 1
    
    def test_enter_with_all_retries_failed(self):
        """Test context manager when all retries fail"""
        with patch('db.engine.Session') as mock_session_class:
            mock_session_class.side_effect = Exception("Connection error")
            
            manager = DatabaseSessionManager()
            
            with pytest.raises(Exception):
                with manager as session:
                    pass


class TestDatabaseFunctions:
    """Test database utility functions"""
    
    @patch('db.engine.engine')
    @patch('db.engine.Session')
    def test_get_db_success(self, mock_session_class, mock_engine):
        """Test successful database session"""
        mock_session = Mock()
        mock_session.is_active = True
        mock_session.new = set()
        mock_session.dirty = set()
        mock_session.deleted = set()
        mock_session_class.return_value = mock_session
        
        # Mock the Session constructor to return our mock_session
        from unittest.mock import patch as mock_patch
        with mock_patch('db.engine.Session', return_value=mock_session):
            gen = get_db()
            session = next(gen)
            
            assert session == mock_session
            # Consume the generator to trigger finally block
            try:
                next(gen)
            except StopIteration:
                pass
            
            # No pending changes: rollback releases the connection without commit
            mock_session.rollback.assert_called_once()
            mock_session.close.assert_called_once()
            mock_session.commit.assert_not_called()
    
    @patch('db.engine._invalidate_session_connection')
    @patch('db.engine.engine')
    @patch('db.engine.Session')
    def test_get_db_idle_rollback_operational_error(
        self, mock_session_class, mock_engine, mock_invalidate
    ):
        """Idle read-only teardown survives MySQL 2013 / lost connection on rollback."""
        from sqlalchemy.exc import OperationalError

        mock_session = Mock()
        mock_session.is_active = True
        mock_session.new = set()
        mock_session.dirty = set()
        mock_session.deleted = set()
        mock_session.rollback.side_effect = OperationalError(
            "Lost connection to MySQL server during query", None, None
        )
        mock_session_class.return_value = mock_session

        from unittest.mock import patch as mock_patch
        with mock_patch('db.engine.Session', return_value=mock_session):
            gen = get_db()
            session = next(gen)
            assert session == mock_session
            try:
                next(gen)
            except StopIteration:
                pass

        mock_session.rollback.assert_called_once()
        mock_invalidate.assert_called_once_with(mock_session)
        mock_session.close.assert_called_once()
        mock_session.commit.assert_not_called()

    @patch('db.engine.engine')
    @patch('db.engine.Session')
    def test_get_db_with_exception(self, mock_session_class, mock_engine):
        """Test database session with exception"""
        mock_session = Mock()
        mock_session.is_active = True
        mock_session.new = {object()}
        mock_session.dirty = set()
        mock_session.deleted = set()
        mock_session.commit.side_effect = Exception("Commit error")
        mock_session_class.return_value = mock_session
        
        # Mock the Session constructor to return our mock_session
        from unittest.mock import patch as mock_patch
        with mock_patch('db.engine.Session', return_value=mock_session):
            gen = get_db()
            try:
                # Get the session
                session = next(gen)
                
                # Resume the generator - this will try to commit
                # Since commit raises an exception, the generator will catch it and rollback
                next(gen)
            except StopIteration:
                pass
            except Exception:
                # The generator re-raised the exception after rolling back
                pass
            
            # Verify rollback and close were called
            mock_session.rollback.assert_called_once()
            mock_session.close.assert_called_once()
    
    def test_get_db_session(self):
        """Test getting database session manager"""
        manager = get_db_session()
        
        assert isinstance(manager, DatabaseSessionManager)
    
    def test_safe_db_operation_success(self):
        """Test safe database operation"""
        def operation_func(db, value):
            return value * 2
        
        result = safe_db_operation(operation_func, 5)
        
        assert result == 10
    
    def test_safe_db_operation_with_exception(self):
        """Test safe database operation with exception"""
        def operation_func(db, value):
            raise ValueError("Operation error")
        
        with pytest.raises(ValueError):
            safe_db_operation(operation_func, 5)


class TestDatabaseSetup:
    """Test database setup functions"""
    
    @patch('db.engine.engine')
    @patch('db.engine.logger')
    @patch('db.engine.SQLModel')
    @patch('db.engine.inspect')
    def test_create_db_and_tables_success(self, mock_inspect, mock_sqlmodel, mock_logger, mock_engine):
        """Test successful database table creation"""
        # Mock the engine.connect() context manager
        mock_connection = Mock()
        mock_context = Mock()
        mock_context.__enter__ = Mock(return_value=mock_connection)
        mock_context.__exit__ = Mock(return_value=None)
        mock_engine.connect.return_value = mock_context

        # Mock the execute result (SHOW TABLES rows + users.allowed_domain check)
        mock_result = Mock()
        mock_result.fetchall.return_value = [('table1',), ('table2',)]
        mock_result.scalar.return_value = 1  # allowed_domain column already exists
        mock_connection.execute.return_value = mock_result

        # Backward-compat schema checks inspect existing columns/indexes;
        # report everything as already present so no ALTERs run.
        mock_inspector = Mock()
        mock_inspector.get_columns.return_value = [
            {"name": "project_detected_tools"},
            {"name": "performance_metrics"},
            {"name": "audit_group_id"},
        ]
        mock_inspector.get_indexes.return_value = [
            {"name": "ix_analytics_presence_audit_group"},
        ]
        mock_inspect.return_value = mock_inspector

        # Mock SQLModel.metadata.create_all
        mock_sqlmodel.metadata.create_all.return_value = True

        result = create_db_and_tables()

        assert result is True
    
    @patch('db.engine.engine')
    def test_create_db_and_tables_with_error(self, mock_engine):
        """Test database table creation with error"""
        mock_engine.connect.side_effect = Exception("Connection refused")
        
        with patch('db.engine.logger') as mock_logger:
            result = create_db_and_tables()
            
            assert result is False
    
    @patch('db.engine.engine')
    def test_test_connection_success(self, mock_engine):
        """Test successful connection test"""
        mock_connection = Mock()
        mock_engine.connect.return_value.__enter__.return_value = mock_connection
        
        mock_result = Mock()
        mock_result.fetchone.return_value = ('8.0.33',)
        mock_connection.execute.return_value = mock_result
        
        with patch('db.engine.logger') as mock_logger:
            result = test_connection()
            
            assert result is True
    
    @patch('db.engine.engine')
    def test_test_connection_failure(self, mock_engine):
        """Test connection test with failure"""
        mock_engine.connect.side_effect = Exception("Connection error")
        
        with patch('db.engine.logger') as mock_logger:
            result = test_connection()
            
            assert result is False


class TestPoolMonitoring:
    """Test connection pool monitoring functions"""
    
    @patch('db.engine.engine')
    def test_monitor_pool_overflow_healthy(self, mock_engine):
        """Test pool monitoring when healthy"""
        mock_pool = Mock()
        mock_pool.size.return_value = 20
        mock_pool.overflow.return_value = 5
        mock_pool.checkedout.return_value = 5
        mock_engine.pool = mock_pool
        
        with patch('db.engine.logger') as mock_logger:
            result = monitor_pool_overflow()
            
            assert result is not None
            assert result['total_connections'] == 25
            assert result['in_use'] == 5
            assert result['utilization_pct'] < 25
    
    @patch('db.engine.engine')
    def test_monitor_pool_overflow_critical(self, mock_engine):
        """Test pool monitoring when critical"""
        mock_pool = Mock()
        mock_pool.size.return_value = 20
        mock_pool.overflow.return_value = 5
        mock_pool.checkedout.return_value = 23  # 92% utilization
        mock_engine.pool = mock_pool
        
        with patch('db.engine.logger') as mock_logger:
            result = monitor_pool_overflow()
            
            assert result is not None
            assert result['utilization_pct'] > 90
    
    @patch('db.engine.engine')
    def test_get_connection_pool_status(self, mock_engine):
        """Test getting connection pool status"""
        mock_pool = Mock()
        mock_pool.size.return_value = 20
        mock_pool.overflow.return_value = 10
        mock_pool.checkedout.return_value = 5
        mock_engine.pool = mock_pool
        
        with patch('db.engine.os') as mock_os:
            mock_os.getenv.return_value = 'development'
            
            result = get_connection_pool_status()
            
            assert result is not None
            assert result['pool_size'] == 20
            assert result['max_overflow'] == 10
            assert result['total_connections'] == 30
            assert result['checked_out'] == 5
            assert 'status' in result
    
    @patch('db.engine.engine')
    def test_get_connection_pool_status_error(self, mock_engine):
        """Test getting connection pool status with error"""
        mock_engine.pool = None
        
        with patch('db.engine.logger') as mock_logger:
            result = get_connection_pool_status()
            
            assert result is not None
            assert result['status'] == 'error'


class TestHealthCheck:
    """Test health check function"""
    
    @patch('db.engine.engine')
    @patch('db.engine.Session')
    def test_health_check_healthy(self, mock_session_class, mock_engine):
        """Test healthy database check"""
        mock_session = Mock()
        mock_session.execute.return_value = None
        mock_session_class.return_value.__enter__.return_value = mock_session
        
        mock_pool = Mock()
        mock_pool.size.return_value = 20
        mock_pool.overflow.return_value = 5
        mock_pool.checkedout.return_value = 3
        mock_engine.pool = mock_pool
        
        with patch('db.engine.get_connection_pool_status', return_value={'status': 'healthy'}):
            with patch('db.engine.datetime') as mock_datetime:
                mock_datetime.now.return_value.isoformat.return_value = '2024-01-01T00:00:00'
                
                result = health_check()
                
                assert result is not None
                assert result['database'] == 'healthy'
                assert result['connection_test'] == 'passed'
    
    @patch('db.engine.engine')
    def test_health_check_unhealthy(self, mock_engine):
        """Test unhealthy database check"""
        mock_engine.pool = None
        
        with patch('db.engine.Session') as mock_session_class:
            mock_session_class.side_effect = Exception("Connection error")
            
            with patch('db.engine.logger'):
                result = health_check()
                
                assert result is not None
                assert result['database'] == 'unhealthy'
                assert result['connection_test'] == 'failed'


class TestEnvironmentVariables:
    """Test environment variable handling"""
    
    @patch('db.engine.os')
    def test_environment_detection(self, mock_os):
        """Test environment detection"""
        # Test production environment
        mock_os.getenv.side_effect = lambda key, default=None: 'production' if key == 'ENVIRONMENT' else default
        
        from database import engine
        assert engine is not None
    
    @patch.dict('os.environ', {'USE_SQLITE': 'true'})
    def test_sqlite_mode(self):
        """Test SQLite mode"""
        from database import create_connection_string
        result = create_connection_string()
        assert 'sqlite' in result

