# main.py - Production version: Camera always on, minimal keyboard interaction

from vision_module import VisionSystem
import robot_moves
import game_logic
import random
from config import USE_ROBOT, ORIGIN_X, ORIGIN_Y, CELL_SIZE, CAMERA_X, CAMERA_Y, CAMERA_Z, CAMERA_R

# ============================================================================
# COORDINATE TRANSFORMATION - User View to Robot Physical Drawing
# ============================================================================

def user_to_robot_physical(user_index):
    """Convert user cell (terminal 1-9) to physical robot drawing position."""
    row = user_index // 3
    col = user_index % 3
    physical = row + col * 3
    return physical

def get_cell_center(user_index):
    """Get center coordinates for drawing, given user cell index."""
    robot_phys = user_to_robot_physical(user_index)
    row = robot_phys % 3
    col = robot_phys // 3
    cx = ORIGIN_X + col * CELL_SIZE + CELL_SIZE // 2
    cy = ORIGIN_Y + row * CELL_SIZE + CELL_SIZE // 2
    return cx, cy

# ============================================================================
# Display Function
# ============================================================================

def print_board(board, human_symbol, ai_symbol):
    """Print board in HUMAN'S VIEWING PERSPECTIVE."""
    print("\n" + "="*35)
    print("  BOARD (Your View)")
    print("  You: {}, Robot: {}".format(human_symbol, ai_symbol))
    print("="*35)
    
    for row in range(3):
        row_cells = []
        for col in range(3):
            idx = row * 3 + col
            if board[idx] != ' ':
                row_cells.append(f" {board[idx]} ")
            else:
                row_cells.append(f" {idx + 1} ")
        print("|".join(row_cells))
        if row < 2:
            print("-----------")
    print("="*35 + "\n")

# ============================================================================
# Delta Logic - Core Fix for "Multiple Moves"
# ============================================================================

def delta_vs_prev(prev_board, detected_board, human_symbol):
    """
    Compare ONLY previously-empty cells (prev_board[i] == ' ').
    
    Returns:
      ('OK', idx)              -> exactly one new move matching human_symbol
      ('ERR_WRONG_SYMBOL', i)  -> exactly one new move but wrong symbol
      ('ERR_ZERO', None)       -> no new move found
      ('ERR_MULTIPLE', idxs)   -> multiple new cells changed
    """
    if detected_board is None or len(detected_board) != 9:
        return ('ERR_ZERO', None)
    
    empties = [i for i in range(9) if prev_board[i] == ' ']
    new_idxs = [i for i in empties if detected_board[i] != ' ']
    
    if not new_idxs:
        return ('ERR_ZERO', None)
    if len(new_idxs) > 1:
        return ('ERR_MULTIPLE', new_idxs)
    
    i = new_idxs[0]
    sym = detected_board[i]
    
    if human_symbol is None:
        return ('OK', i)  # First move - accept any symbol
    return ('OK', i) if sym == human_symbol else ('ERR_WRONG_SYMBOL', i)

# ============================================================================
# Annotation Drawing (D for Draw, E for Error)
# ============================================================================

def draw_error_E(device):
    """Draw 'E' at a SAFE, REACHABLE position."""
    if not device:
        return
    try:
        # Use your calibrated safe position
        ex = 299.3
        ey = 46.0
        
        print(f"  Drawing E at ({ex}, {ey})...")
        robot_moves.drawE(device, ex, ey)
        print("  ✓ E drawn")
    except Exception as e:
        print(f"[warn] draw_error_E skipped: {e}")

def draw_D_or_E_annotation(device, symbol_char):
    """Draw D (draw) or E (error) at a SAFE position."""
    if not device:
        return
    try:
        # Use your calibrated safe position
        ax = 299.3
        ay = 46.0
        
        print(f"  Drawing {symbol_char} at ({ax}, {ay})...")
        if symbol_char == 'D':
            robot_moves.drawD(device, ax, ay)
        elif symbol_char == 'E':
            robot_moves.drawE(device, ax, ay)
        print(f"  ✓ {symbol_char} drawn")
    except Exception as e:
        print(f"[warn] draw_{symbol_char} skipped: {e}")


# ============================================================================
# Input Functions
# ============================================================================

def get_human_move_camera(prev_board, vision, device, human_symbol=None):
    """
    Get human move using camera with STRICT DELTA LOGIC.
    Compares only against prev_board (state before this capture).
    No confirmations - auto-accepts exactly one valid new move.
    
    Returns: (move_idx, detected_symbol) or (None, None) on failure after retries
    """
    print("\n" + "="*70)
    if human_symbol:
        print(f"📷 CAMERA DETECTION - Draw your {human_symbol}")
    else:
        print(f"📷 CAMERA DETECTION - Draw your symbol (X or O)")
    print("="*70)
    print(f"1. Draw your symbol on ONE empty cell")
    print("2. Press SPACE to capture")
    print()
    
    MAX_RETRIES = 3
    
    for attempt in range(1, MAX_RETRIES + 1):
        print(f"\n[Attempt {attempt}/{MAX_RETRIES}]")
        
        detected_board = vision.capture_and_detect(expected_board=prev_board)
        
        if detected_board is None:
            print("❌ Capture cancelled or failed")
            continue
        
        verdict, data = delta_vs_prev(prev_board, detected_board, human_symbol)
        
        if verdict == 'OK':
            move_idx = data
            detected_symbol = detected_board[move_idx]
            print(f"\n✓ Detected: {detected_symbol} at cell {move_idx + 1}")
            return move_idx, detected_symbol
        
        elif verdict == 'ERR_WRONG_SYMBOL':
            print(f"❌ Wrong symbol detected at cell {data + 1}!")
            print("   Drawing 'E' and retrying...")
            draw_error_E(device)
        
        elif verdict == 'ERR_ZERO':
            print("❌ No new move detected!")
            print("   Drawing 'E' and retrying...")
            draw_error_E(device)
        
        elif verdict == 'ERR_MULTIPLE':
            print(f"❌ Multiple new cells detected: {[i+1 for i in data]}")
            print("   Drawing 'E' and retrying...")
            draw_error_E(device)
    
    print(f"\n⚠️  Max attempts reached.")
    return None, None

# ============================================================================
# Main Game
# ============================================================================

def main():
    print("\n" + "="*70)
    print(" "*20 + "TIC-TAC-TOE WITH DOBOT")
    print("="*70)
    
    # Initialize vision
    vision = VisionSystem()
    if not vision.initialize():
        print("ERROR: Could not initialize camera!")
        return
    
    # Camera alignment
    align = input("\nAlign camera? (y/n): ").strip().lower()
    if align == 'y':
        vision.align_camera()
    else:
        print("✓ Using defaults")
        vision._update_grid_cells()
    
    # Robot setup
    device = None
    if USE_ROBOT:
        device = robot_moves.get_device()
        draw = input("\nDraw grid? (y/n): ").strip().lower()
        if device and draw == 'y':
            print("Drawing grid...")
            robot_moves.draw_grid_on_device(device, ORIGIN_X, ORIGIN_Y, CELL_SIZE)
            print("✓ Done")
    
    # Always move to camera position before game starts
    if device:
        print("Moving to camera position...")
        robot_moves.move_to_camera_position(device, CAMERA_X, CAMERA_Y, CAMERA_Z, CAMERA_R)
    
    # Game setup
    board = [' '] * 9
    prev_board = board.copy()
    
    print("\n" + "="*70)
    print("GAME SETUP")
    print("="*70)
    
    # REMOVED: use_camera prompt - always use camera
    
    # BONUS: Who goes first?
    first_player = input("\nWho goes first? (H=Human, R=Robot): ").strip().upper()
    if first_player not in ['H', 'R']:
        first_player = 'H'  # default to human
    
    human_symbol = None
    ai_symbol = None
    turn = 'human' if first_player == 'H' else 'robot'
    
    # If robot goes first, choose symbol and draw
    if first_player == 'R':
        ai_symbol = random.choice(['X', 'O'])
        human_symbol = 'O' if ai_symbol == 'X' else 'X'
        print(f"\n✓ Robot goes first! Robot={ai_symbol}, You={human_symbol}")
    else:
        # Human first - auto-detect from first move
        print("\n✓ Human first - symbol will be auto-detected from first move")
    
    print("\n" + "="*70)
    print(" "*25 + "GAME START")
    print("="*70)
    
    if human_symbol and ai_symbol:
        print_board(board, human_symbol, ai_symbol)
    
    # Game loop
    move_num = 0
    
    while True:
        move_num += 1
        print(f"\n{'='*70}")
        print(f"MOVE #{move_num} - {turn.upper()} TURN")
        print('='*70)
        
        if turn == 'human':
            print(f"\n👤 YOUR TURN" + (f" ({human_symbol})" if human_symbol else ""))
            print("-" * 50)
            
            if human_symbol:
                print_board(board, human_symbol, ai_symbol)
            
            # Move robot to camera position BEFORE detection
            if device:
                print("📷 Moving robot to camera position...")
                robot_moves.move_to_camera_position(device, CAMERA_X, CAMERA_Y, CAMERA_Z, CAMERA_R)
            
            # ALWAYS use camera (no manual fallback in production mode)
            move_idx, detected_symbol = get_human_move_camera(prev_board, vision, device, human_symbol)
            
            if move_idx is None:
                print("⚠️  Could not detect move after max attempts. Please try again.")
                continue  # Retry same turn instead of ending game
            
            # First move - auto-detect symbol (only if not already set)
            if human_symbol is None:
                human_symbol = detected_symbol
                ai_symbol = 'O' if human_symbol == 'X' else 'X'
                print(f"\n✓ Symbols set: Human={human_symbol}, Robot={ai_symbol}")
            
            board[move_idx] = human_symbol
            prev_board = board.copy()
            print(f"\n✓ You played {human_symbol} at cell {move_idx + 1}")
            turn = 'robot'
            
        else:  # robot turn
            print(f"\n🤖 ROBOT TURN ({ai_symbol})")
            print("-" * 50)
            print_board(board, human_symbol, ai_symbol)
            
            print("Thinking...")
            move_idx = game_logic.get_best_move(board, ai_symbol)
            
            if move_idx is None:
                print("No moves!")
                break
            
            board[move_idx] = ai_symbol
            print(f"✓ Robot plays {ai_symbol} at cell {move_idx + 1}")
            
            # Draw on physical board
            if device:
                print("Drawing...")
                cx, cy = get_cell_center(move_idx)
                if ai_symbol == 'X':
                    robot_moves.drawX(device, cx, cy, CELL_SIZE // 2)
                else:
                    robot_moves.drawO(device, cx, cy, CELL_SIZE // 3)
                
                print("Returning to camera position...")
                robot_moves.move_to_camera_position(device, CAMERA_X, CAMERA_Y, CAMERA_Z, CAMERA_R)
                print("✓ Drawn")
            
            prev_board = board.copy()
            turn = 'human'
        
        # Show updated board
        print_board(board, human_symbol, ai_symbol)
        
        # Check winner
        winner = game_logic.check_winner(board)
        if winner:
            print("\n" + "="*70)
            print(" "*25 + "GAME OVER")
            print("="*70)
            
            if winner == 'D':
                print("\n🤝 DRAW!")
                if device:
                    draw_D_or_E_annotation(device, 'D')
            else:
                if winner == human_symbol:
                    print(f"\n🎉 YOU WIN! ({human_symbol})")
                else:
                    print(f"\n🤖 ROBOT WINS! ({ai_symbol})")
                
                if device:
                    winning_line = game_logic.get_winning_line(board)
                    if winning_line:
                        print("Drawing strike line...")
                        robot_line = tuple(user_to_robot_physical(idx) for idx in winning_line)
                        robot_moves.strike_line(device, ORIGIN_X, ORIGIN_Y, CELL_SIZE, robot_line)
                        print("✓ Strike line drawn")
            
            print("="*70)
            break
    
    # Cleanup
    vision.close()
    if device:
        device.close()
    print("\n✓ Game ended\n")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted")
    except Exception as e:
        print(f"\n\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
