# Спільне для тестів «Мій голос»: налаштування (sett.js) — групи → рядки → сторінки, перша настройка.
def sopen(pg, page=None):
    """Відкрити налаштування: список груп або одразу сторінку (who, sp, type, voice, touch, guard, hear, sos, card, about…)."""
    pg.evaluate('p=>p?settOpen(p):settOpen()', page); pg.wait_for_timeout(60)


def sclose(pg):
    """Закрити налаштування зовсім (з будь-якої сторінки)."""
    pg.evaluate('settClose()'); pg.wait_for_timeout(60)


def setv(pg, ident, val):
    """Змінити налаштування так, як це робить людина на його сторінці: список, галочка або вибір зі списку кнопок."""
    ok = pg.evaluate("""([id,v])=>{
      const on=()=>settIsOpen()&&document.querySelector('#sett #'+id);
      let e=on();if(!e)for(const p of Object.keys(SB)){if(p==='taps')continue;settOpen(p);e=on();if(e)break}
      if(!e)return false;
      if(e.tagName==='SELECT'){if(![...e.options].some(o=>o.value===String(v)))return false;e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));return true}
      if(e.type==='checkbox'){if(e.checked!==v)e.click();return true}
      const b=e.querySelector('[data-v="'+v+'"]');if(!b)return false;b.click();return true}""", [ident, val])
    assert ok, 'немає налаштування ' + ident + ' = ' + str(val)
    pg.wait_for_timeout(60)


def wizard(pg, profile, hands):
    """Пройти першу настройку: для кого і як працюють руки."""
    pg.click('#suNext'); pg.click('#suNext'); pg.click(f'#suPf [data-v={profile}]'); pg.click('#suNext')
    pg.click(f'#suSel [data-v={hands}]'); pg.click('#suNext'); pg.click('#suNext'); pg.wait_for_timeout(150)
