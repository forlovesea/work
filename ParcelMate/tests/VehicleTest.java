package kr.parcelmate;

import java.util.*;

public class VehicleTest {
    public static void main(String[] args){
        for(String make:new String[]{"기아","현대"}){
            Set<String> names=new HashSet<>();
            EnumSet<Vehicle.Layout> layouts=EnumSet.noneOf(Vehicle.Layout.class);
            for(Vehicle model:Vehicle.models(make)){
                if(model.name.isBlank() || !names.add(model.name))throw new AssertionError(model.name);
                layouts.add(model.layout);
                Vehicle.Floor floor=model.floor();
                if(floor!=null && (floor.width<=0 || floor.depth<=0 || floor.source.isBlank()))
                    throw new AssertionError(model.name);
                if((model.name.equals("카니발") || model.name.equals("팰리세이드")) && floor==null)
                    throw new AssertionError(model.name);
            }
            if(!names.contains(make.equals("기아")?"카니발":"팰리세이드")
                    || layouts.size()!=Vehicle.Layout.values().length)throw new AssertionError(make);
            System.out.println(make+" "+names.size()+" models, "+layouts.size()+" layouts");
        }
    }
}
