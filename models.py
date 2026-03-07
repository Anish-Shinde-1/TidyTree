class Entity : 
    def __init__(self, name, old_loc, new_loc):
        self.name = name
        self.old_loc = old_loc
        self.new_loc = new_loc
        print(f"[ENTITY] Registered move operation for '{self.name}'")
    
    def to_dict(self) -> dict :
        d = {
            "name" : self.name,
            "old_loc" : str(self.old_loc),
            "new_loc" : str(self.new_loc)
        }
        return d